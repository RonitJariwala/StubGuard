"""Simulate a year of payroll for a fictional employee so that every number on a
genuine synthetic stub is internally consistent, including YTD totals.

Federal and state withholding use SIMPLIFIED approximations (good enough for
plausibility checks, not real withholding tables). FICA follows the statute.
"""
from __future__ import annotations

import calendar
import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional

from stubguard import constants as C

from . import people

# Simplified 2026 single-filer brackets (annual taxable income) and std deduction
BRACKETS = [(12_400, 0.10), (50_400, 0.12), (105_700, 0.22), (201_775, 0.24),
            (256_225, 0.32), (640_600, 0.35), (float("inf"), 0.37)]
STD_DEDUCTION = 16_100


@dataclass
class Profile:
    employer: str
    employer_addr: str
    ein: str
    employee: str
    employee_id: str
    ssn_last4: str
    address: str
    state: str
    pay_type: str                 # salary | hourly
    frequency: str
    annual_salary: float = 0.0
    hourly_rate: float = 0.0
    k401_pct: float = 0.0
    health_per_period: float = 0.0
    fit_factor: float = 1.0       # stands in for W-4 differences
    hire_period: int = 1          # 1 = employed all year
    pay_lag_days: int = 5


@dataclass
class Line:
    key: str
    current: float
    ytd: float
    rate: Optional[float] = None
    hours: Optional[float] = None


@dataclass
class StubData:
    profile: Profile
    period_start: date
    period_end: date
    pay_date: date
    period_no: int
    earnings: list[Line] = field(default_factory=list)
    deductions: list[Line] = field(default_factory=list)
    gross: Line = None
    total_ded: Line = None
    net: Line = None


def random_profile(rng: random.Random) -> Profile:
    addr, state = people.address(rng)
    emp_addr, _ = people.address(rng, state)
    pay_type = rng.choice(["salary", "hourly", "hourly"])
    freq = rng.choices(["weekly", "biweekly", "semimonthly", "monthly"], [2, 5, 2, 1])[0]
    return Profile(
        employer=people.employer(rng), employer_addr=emp_addr, ein=people.ein(rng),
        employee=people.person(rng), employee_id=f"{rng.randint(1000, 99999):06d}",
        ssn_last4=f"{rng.randint(0, 9999):04d}", address=addr, state=state,
        pay_type=pay_type, frequency=freq,
        annual_salary=round(rng.uniform(32_000, 160_000), -2),
        hourly_rate=rng.randrange(1500, 6000, 50) / 100,      # multiples of $0.50
        k401_pct=rng.choice([0, 0, 0.03, 0.04, 0.05, 0.06, 0.08, 0.10]),
        health_per_period=rng.choice([0, 0, round(rng.uniform(25, 260), 2)]),
        fit_factor=rng.uniform(0.6, 1.25),
        hire_period=1 if rng.random() > 0.12 else rng.randint(2, 10),
        pay_lag_days=rng.choice([5, 6]),
    )


def _business_day_back(d: date) -> date:
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def schedule(year: int, freq: str, lag: int = 5) -> list[tuple[date, date, date]]:
    """(period_start, period_end, pay_date) for every pay date in `year`."""
    out = []
    if freq in ("weekly", "biweekly"):
        step = 7 if freq == "weekly" else 14
        d = date(year, 1, 2)
        while d.weekday() != 4:          # first Friday on/after Jan 2
            d += timedelta(days=1)
        while d.year == year:
            end = d - timedelta(days=lag)
            out.append((end - timedelta(days=step - 1), end, d))
            d += timedelta(days=step)
    elif freq == "semimonthly":
        for m in range(1, 13):
            last = calendar.monthrange(year, m)[1]
            for s, e in ((1, 15), (16, last)):
                end = date(year, m, e)
                pay = _business_day_back(end + timedelta(days=5))
                out.append((date(year, m, s), end, pay))
    else:  # monthly, paid on the last business day of the month
        for m in range(1, 13):
            last = date(year, m, calendar.monthrange(year, m)[1])
            out.append((date(year, m, 1), last, _business_day_back(last)))
    return out


def federal_withholding(taxable_period: float, periods: int, factor: float) -> float:
    annual = max(0.0, taxable_period * periods - STD_DEDUCTION)
    tax, lower = 0.0, 0.0
    for upper, rate in BRACKETS:
        if annual > lower:
            tax += (min(annual, upper) - lower) * rate
        lower = upper
    return max(0.0, round(tax * factor / periods, 2))


def simulate(profile: Profile, year: int, period_no: int, rng: random.Random,
             salary_override: Optional[float] = None) -> StubData:
    sched = schedule(year, profile.frequency, profile.pay_lag_days)
    period_no = max(profile.hire_period, min(period_no, len(sched)))
    P = C.PERIODS_PER_YEAR[profile.frequency]
    weeks = 52 / P
    base = C.SS_WAGE_BASE.get(year, max(C.SS_WAGE_BASE.values()))
    state_rate = 0.0 if profile.state in C.NO_WAGE_TAX_STATES else people.STATE_RATE.get(profile.state, 0.04)
    salary = salary_override or profile.annual_salary

    ytd: dict[str, float] = {}
    ytd_fica = 0.0
    cur: dict[str, Line] = {}
    for i in range(profile.hire_period, period_no + 1):
        earn: list[Line] = []
        if profile.pay_type == "salary":
            earn.append(Line("salary", round(salary / P, 2), 0))
            if rng.random() < 0.04:
                earn.append(Line("bonus", round(rng.uniform(200, 2500), 2), 0))
        else:
            r = profile.hourly_rate
            reg_h = round(40 * weeks * rng.uniform(0.82, 1.0) * 4) / 4
            earn.append(Line("regular", round(r * reg_h, 2), 0, r, reg_h))
            if rng.random() < 0.35:
                ot_h = rng.randint(1, 40) / 4 * (2 if weeks > 1.5 else 1)
                earn.append(Line("overtime", round(r * 1.5 * ot_h, 2), 0, round(r * 1.5, 2), ot_h))
        gross = round(sum(e.current for e in earn), 2)
        k401 = round(gross * profile.k401_pct, 2)
        health = profile.health_per_period
        fica_w = gross - health
        ss_taxable = min(fica_w, max(0.0, base - ytd_fica))
        ss = round(ss_taxable * C.SS_RATE, 2)
        addl = max(0.0, ytd_fica + fica_w - max(C.ADDL_MEDICARE_THRESHOLD, ytd_fica))
        med = round(fica_w * C.MEDICARE_RATE + addl * C.ADDL_MEDICARE_RATE, 2)
        ytd_fica += fica_w
        taxable = gross - k401 - health
        fit = federal_withholding(taxable, P, profile.fit_factor)
        sit = round(taxable * state_rate, 2)

        ded = [Line("fit", fit, 0), Line("ss", ss, 0), Line("medicare", med, 0)]
        if state_rate:
            ded.append(Line("sit", sit, 0))
        if k401:
            ded.append(Line("k401", k401, 0))
        if health:
            ded.append(Line("health", health, 0))
        total = round(sum(d.current for d in ded), 2)
        net = round(gross - total, 2)

        cur = {}
        for ln in earn + ded + [Line("gross", gross, 0), Line("total_ded", total, 0), Line("net", net, 0)]:
            k = ln.key if ln.key not in ("regular", "overtime", "salary", "bonus") else "earn:" + ln.key
            ytd[k] = round(ytd.get(k, 0.0) + ln.current, 2)
            cur[k] = ln
    # earnings that appeared earlier in the year but not this period still show YTD
    for k in ytd:
        if k.startswith("earn:") and k not in cur:
            cur[k] = Line(k.split(":")[1], 0.0, 0)
    for k, ln in cur.items():
        ln.ytd = ytd[k]

    s, e, p = sched[period_no - 1]
    order = ["regular", "overtime", "salary", "bonus"]
    earnings = sorted((cur[k] for k in cur if k.startswith("earn:")), key=lambda l: order.index(l.key))
    dorder = ["fit", "ss", "medicare", "sit", "k401", "health"]
    deductions = [cur[k] for k in dorder if k in cur]
    return StubData(profile, s, e, p, period_no, earnings, deductions,
                    cur["gross"], cur["total_ded"], cur["net"])
