"""Explainable consistency checks on an extracted pay stub.

Each rule returns a Finding. Weights express how strongly a FAILURE suggests
tampering (0..1). Rules skip themselves when the fields they need are missing,
so a sparse extraction lowers coverage instead of creating false alarms.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Callable, Optional

from . import constants as C
from .models import Finding, PayStub

MONEY_TOL = 0.015     # dollars; rounding to the cent
RATE_TOL = 0.02       # dollars per line for FICA rounding


def _f(cid, cat, status, weight, msg, **detail) -> Finding:
    return Finding(cid, cat, status, weight, msg, detail)


def _skip(cid, cat, msg="Not enough data") -> Finding:
    return Finding(cid, cat, "skip", 0.0, msg, {})


def _close(a: float, b: float, tol: float = MONEY_TOL) -> bool:
    return abs(a - b) <= tol + 1e-9


def _year(stub: PayStub) -> Optional[int]:
    d = stub.pay_date or stub.period_end
    return d.year if d else None


# --------------------------------------------------------------------------- math
def earnings_sum(stub: PayStub) -> Finding:
    cid = "math.earnings_sum"
    if not stub.earnings or not stub.gross or stub.gross.current is None:
        return _skip(cid, "math")
    total = round(sum(e.current or 0 for e in stub.earnings), 2)
    if _close(total, stub.gross.current):
        return _f(cid, "math", "pass", 0.9, "Earnings lines add up to gross pay")
    return _f(cid, "math", "fail", 0.9,
              f"Earnings lines total ${total:,.2f} but gross pay shows ${stub.gross.current:,.2f}",
              expected=total, shown=stub.gross.current)


def hours_times_rate(stub: PayStub) -> Finding:
    cid = "math.hours_x_rate"
    rows = [e for e in stub.earnings if e.rate and e.hours and e.current is not None]
    if not rows:
        return _skip(cid, "math", "No hourly lines")
    bad = [e for e in rows if not _close(round(e.rate * e.hours, 2), e.current, 0.02)]
    if not bad:
        return _f(cid, "math", "pass", 0.8, "Hours x rate matches each hourly line")
    e = bad[0]
    return _f(cid, "math", "fail", 0.8,
              f"{e.label}: {e.hours:g} h x ${e.rate:,.2f} = ${e.rate * e.hours:,.2f}, "
              f"but the line shows ${e.current:,.2f}", line=e.label)


def deductions_sum(stub: PayStub) -> Finding:
    cid = "math.deductions_sum"
    if not stub.deductions or not stub.total_deductions or stub.total_deductions.current is None:
        return _skip(cid, "math")
    total = round(sum(d.current or 0 for d in stub.deductions.values()), 2)
    if _close(total, stub.total_deductions.current):
        return _f(cid, "math", "pass", 0.85, "Deduction lines add up to total deductions")
    return _f(cid, "math", "fail", 0.85,
              f"Deduction lines total ${total:,.2f} but total deductions shows "
              f"${stub.total_deductions.current:,.2f}", expected=total)


def net_equation(stub: PayStub) -> Finding:
    cid = "math.net_equation"
    g, n = stub.gross, stub.net
    if not g or not n or g.current is None or n.current is None:
        return _skip(cid, "math")
    if stub.total_deductions and stub.total_deductions.current is not None:
        ded = stub.total_deductions.current
    elif stub.deductions:
        ded = sum(d.current or 0 for d in stub.deductions.values())
    else:
        return _skip(cid, "math")
    expected = round(g.current - ded, 2)
    if _close(expected, n.current):
        return _f(cid, "math", "pass", 0.95, "Gross minus deductions equals net pay")
    return _f(cid, "math", "fail", 0.95,
              f"Gross ${g.current:,.2f} minus deductions ${ded:,.2f} = ${expected:,.2f}, "
              f"but net pay shows ${n.current:,.2f}", expected=expected, shown=n.current,
              delta=round(n.current - expected, 2))


# --------------------------------------------------------------------------- statutory
def _fica_wage_bounds(stub: PayStub) -> tuple[float, float]:
    """Social Security / Medicare wages = gross minus Section 125 items (health,
    dental, FSA...). 401(k) deferrals do NOT reduce them. Any non-tax deduction
    other than 401(k) is treated as potentially pre-tax, to stay lenient."""
    g = stub.gross.current
    taxes = {"fit", "ss", "medicare", "sit", "k401"}
    sec125 = sum((d.current or 0) for k, d in stub.deductions.items() if k not in taxes)
    return g - sec125, g


def ss_rate(stub: PayStub) -> Finding:
    cid = "statutory.social_security_rate"
    ss = stub.deductions.get("ss")
    if not ss or ss.current is None or not stub.gross or stub.gross.current is None:
        return _skip(cid, "statutory")
    year = _year(stub)
    base = C.SS_WAGE_BASE.get(year or 0)
    lo, hi = _fica_wage_bounds(stub)
    # Wage-base cap: if YTD SS has reached the cap, current SS may be reduced or zero.
    capped = bool(base and ss.ytd is not None and ss.ytd >= round(base * C.SS_RATE, 2) - 1)
    if capped and ss.current <= hi * C.SS_RATE + RATE_TOL:
        return _f(cid, "statutory", "pass", 0.9, "Social Security at or near the annual wage-base cap")
    if lo * C.SS_RATE - RATE_TOL <= ss.current <= hi * C.SS_RATE + RATE_TOL:
        return _f(cid, "statutory", "pass", 0.9, "Social Security withholding is 6.2% of wages")
    implied = ss.current / stub.gross.current if stub.gross.current else 0
    return _f(cid, "statutory", "fail", 0.9,
              f"Social Security is {implied:.2%} of gross; the statutory employee rate is 6.2% "
              f"(expected about ${hi * C.SS_RATE:,.2f})", implied_rate=round(implied, 5))


def medicare_rate(stub: PayStub) -> Finding:
    cid = "statutory.medicare_rate"
    med = stub.deductions.get("medicare")
    if not med or med.current is None or not stub.gross or stub.gross.current is None:
        return _skip(cid, "statutory")
    lo, hi = _fica_wage_bounds(stub)
    hi_rate = C.MEDICARE_RATE
    if stub.gross.ytd and stub.gross.ytd > C.ADDL_MEDICARE_THRESHOLD:
        hi_rate += C.ADDL_MEDICARE_RATE
    if lo * C.MEDICARE_RATE - RATE_TOL <= med.current <= hi * hi_rate + RATE_TOL:
        return _f(cid, "statutory", "pass", 0.85, "Medicare withholding is 1.45% of wages")
    implied = med.current / stub.gross.current if stub.gross.current else 0
    return _f(cid, "statutory", "fail", 0.85,
              f"Medicare is {implied:.2%} of gross; the statutory employee rate is 1.45%",
              implied_rate=round(implied, 5))


def ss_medicare_ratio(stub: PayStub) -> Finding:
    """6.2 / 1.45 = 4.276. Holds whatever the wage base is, until SS caps out."""
    cid = "statutory.ss_medicare_ratio"
    ss, med = stub.deductions.get("ss"), stub.deductions.get("medicare")
    if not ss or not med or not ss.current or not med.current:
        return _skip(cid, "statutory")
    if stub.gross and stub.gross.ytd and stub.gross.ytd > C.ADDL_MEDICARE_THRESHOLD:
        return _skip(cid, "statutory", "Additional Medicare tax may apply")
    year = _year(stub)
    base = C.SS_WAGE_BASE.get(year or 0)
    if base and ss.ytd and ss.ytd >= base * C.SS_RATE - 1:
        return _skip(cid, "statutory", "Social Security capped")
    ratio = ss.current / med.current
    target = C.SS_RATE / C.MEDICARE_RATE
    if abs(ratio - target) <= 0.03:
        return _f(cid, "statutory", "pass", 0.7, "Social Security / Medicare ratio is consistent")
    return _f(cid, "statutory", "fail", 0.7,
              f"Social Security / Medicare ratio is {ratio:.2f}; payroll systems produce {target:.2f}",
              ratio=round(ratio, 4))


def state_tax(stub: PayStub) -> Finding:
    cid = "statutory.state_tax"
    sit = stub.deductions.get("sit")
    st = stub.work_state
    if not st:
        return _skip(cid, "statutory", "Work state not found")
    if st not in C.US_STATES:
        return _f(cid, "statutory", "warn", 0.3, f"'{st}' is not a valid US state code")
    if st in C.NO_WAGE_TAX_STATES:
        if sit and (sit.current or 0) > 0:
            return _f(cid, "statutory", "fail", 0.8,
                      f"{st} has no state income tax on wages, but ${sit.current:,.2f} was withheld")
        return _f(cid, "statutory", "pass", 0.8, f"No state income tax for {st}, as expected")
    if sit and stub.gross and stub.gross.current and sit.current:
        r = sit.current / stub.gross.current
        if r > 0.12:
            return _f(cid, "statutory", "warn", 0.4, f"State tax is {r:.1%} of gross, unusually high")
    return _f(cid, "statutory", "pass", 0.4, "State withholding is plausible")


def federal_tax(stub: PayStub) -> Finding:
    cid = "statutory.federal_tax"
    fit = stub.deductions.get("fit")
    if not fit or fit.current is None or not stub.gross or not stub.gross.current:
        return _skip(cid, "statutory")
    r = fit.current / stub.gross.current
    if r < 0 or r > 0.37:
        return _f(cid, "statutory", "fail", 0.5,
                  f"Federal withholding is {r:.1%} of gross, outside any plausible range")
    return _f(cid, "statutory", "pass", 0.5, "Federal withholding is within a plausible range")


# --------------------------------------------------------------------------- ytd
def _periods_elapsed(stub: PayStub) -> Optional[float]:
    d = stub.pay_date or stub.period_end
    if not d or not stub.pay_frequency:
        return None
    doy = d.timetuple().tm_yday
    return max(1.0, doy / C.AVG_PERIOD_DAYS[stub.pay_frequency])


def base_pay_line(stub: PayStub):
    """The recurring pay line (salary / regular wages). Bonuses and overtime are
    irregular, so YTD-vs-periods logic should use this line when available."""
    for e in stub.earnings:
        lab = e.label.lower()
        if (lab.startswith("salary") or lab.startswith("regular")) and e.current and e.ytd:
            return e
    return stub.gross


def ytd_vs_periods(stub: PayStub) -> Finding:
    cid = "ytd.periods_consistency"
    g = base_pay_line(stub)
    n = _periods_elapsed(stub)
    if not g or not g.current or not g.ytd or n is None:
        return _skip(cid, "ytd")
    ratio = g.ytd / g.current
    hourly = any(e.hours for e in stub.earnings)
    upper = (n + 1.0) * (1.6 if hourly else 1.05)
    if ratio < 0.999:
        return _f(cid, "ytd", "fail", 0.85,
                  f"Year-to-date {g.label} (${g.ytd:,.2f}) is less than this period's amount", ratio=ratio)
    if ratio > upper:
        return _f(cid, "ytd", "fail", 0.75,
                  f"YTD {g.label} equals {ratio:.1f} pay periods at this rate, but only about "
                  f"{n:.0f} {stub.pay_frequency} periods have passed this year",
                  ratio=round(ratio, 2), periods=round(n, 1))
    if not hourly and ratio < n - 1.5:
        return _f(cid, "ytd", "warn", 0.35,
                  f"YTD {g.label} covers about {ratio:.1f} periods but ~{n:.0f} have passed "
                  "(possible mid-year hire or recent raise)", ratio=round(ratio, 2), periods=round(n, 1))
    return _f(cid, "ytd", "pass", 0.75, "YTD gross is consistent with periods elapsed")


def ytd_net_equation(stub: PayStub) -> Finding:
    cid = "ytd.net_equation"
    g, n, t = stub.gross, stub.net, stub.total_deductions
    if not g or not n or not t or None in (g.ytd, n.ytd, t.ytd):
        return _skip(cid, "ytd")
    expected = round(g.ytd - t.ytd, 2)
    if _close(expected, n.ytd, 0.02):
        return _f(cid, "ytd", "pass", 0.8, "YTD gross minus YTD deductions equals YTD net")
    return _f(cid, "ytd", "fail", 0.8,
              f"YTD gross ${g.ytd:,.2f} minus YTD deductions ${t.ytd:,.2f} = ${expected:,.2f}, "
              f"but YTD net shows ${n.ytd:,.2f}")


def ytd_not_below_current(stub: PayStub) -> Finding:
    cid = "ytd.not_below_current"
    items = [*stub.earnings, *stub.deductions.values(),
             *(x for x in (stub.gross, stub.net, stub.total_deductions) if x)]
    items = [i for i in items if i.current is not None and i.ytd is not None]
    if not items:
        return _skip(cid, "ytd")
    bad = [i for i in items if i.ytd + MONEY_TOL < i.current]
    if not bad:
        return _f(cid, "ytd", "pass", 0.85, "Every YTD amount is at least the current amount")
    return _f(cid, "ytd", "fail", 0.85,
              f"YTD is smaller than the current amount for: {', '.join(i.label for i in bad[:4])}")


def ss_ytd_cap(stub: PayStub) -> Finding:
    cid = "ytd.social_security_cap"
    ss = stub.deductions.get("ss")
    base = C.SS_WAGE_BASE.get(_year(stub) or 0)
    if not ss or ss.ytd is None or not base:
        return _skip(cid, "ytd")
    cap = round(base * C.SS_RATE, 2)
    if ss.ytd <= cap + 0.5:
        return _f(cid, "ytd", "pass", 0.8, "YTD Social Security is within the annual maximum")
    return _f(cid, "ytd", "fail", 0.8,
              f"YTD Social Security ${ss.ytd:,.2f} exceeds the {_year(stub)} maximum of ${cap:,.2f}")


# --------------------------------------------------------------------------- dates
def date_sanity(stub: PayStub) -> Finding:
    cid = "dates.pay_period"
    s, e, p = stub.period_start, stub.period_end, stub.pay_date
    if not (s and e and p):
        return _skip(cid, "dates")
    problems = []
    if e < s:
        problems.append("period ends before it starts")
    if p < e - timedelta(days=3):
        problems.append("pay date is before the period ends")
    if (p - e).days > 21:
        problems.append(f"pay date is {(p - e).days} days after the period ends")
    if stub.pay_frequency:
        lo, hi = C.PERIOD_LENGTH_DAYS[stub.pay_frequency]
        length = (e - s).days + 1
        if not lo <= length <= hi:
            problems.append(f"a {length}-day period doesn't match a {stub.pay_frequency} schedule")
    if problems:
        return _f(cid, "dates", "fail", 0.7, "Date problems: " + "; ".join(problems))
    if p.weekday() >= 5:
        return _f(cid, "dates", "warn", 0.3,
                  f"Pay date {p:%m/%d/%Y} falls on a {p:%A}; payroll normally pays on business days")
    return _f(cid, "dates", "pass", 0.7, "Pay period and pay date are consistent")


# --------------------------------------------------------------------------- identity
def ein_format(stub: PayStub) -> Finding:
    cid = "identity.ein"
    if not stub.ein:
        return _skip(cid, "identity", "No EIN on document")
    if stub.ein[:2] in C.INVALID_EIN_PREFIXES:
        return _f(cid, "identity", "fail", 0.6,
                  f"EIN prefix {stub.ein[:2]} has never been issued by the IRS")
    return _f(cid, "identity", "pass", 0.6, "EIN format is valid")


ALL_RULES: list[Callable[[PayStub], Finding]] = [
    earnings_sum, hours_times_rate, deductions_sum, net_equation,
    ss_rate, medicare_rate, ss_medicare_ratio, state_tax, federal_tax,
    ytd_vs_periods, ytd_net_equation, ytd_not_below_current, ss_ytd_cap,
    date_sanity, ein_format,
]


def run_rules(stub: PayStub) -> list[Finding]:
    out = []
    for rule in ALL_RULES:
        try:
            out.append(rule(stub))
        except Exception as exc:  # a rule bug must never crash an analysis
            out.append(Finding(rule.__name__, "extraction", "skip", 0.0, f"Rule error: {exc}"))
    return out
