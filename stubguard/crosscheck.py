"""Checks across one person's documents: pay stubs against each other and against bank deposits."""

from __future__ import annotations

import re
from datetime import timedelta

from .bank import BankStatement
from .models import PayStub

TOL = 0.02
GAP_DAYS = {"weekly": (5, 9), "biweekly": (12, 16), "semimonthly": (12, 19), "monthly": (26, 35)}


def same_person(a: str | None, b: str | None) -> bool:
    """First and last name match, ignoring case, middle initials and 'Last, First' order."""

    def key(n):
        if n.count(",") == 1:
            last, first = n.split(",")
            n = f"{first} {last}"
        parts = [p for p in re.sub(r"[^a-z ]", " ", n.lower()).split() if len(p) > 1]
        return (parts[0], parts[-1]) if len(parts) >= 2 else None

    return bool(a and b and key(a) and key(a) == key(b))


def money(v: float) -> str:
    return f"${v:,.2f}"


def paychecks_vs_deposits(stubs: list[tuple[str, PayStub]], statements: list[tuple[str, BankStatement]]) -> list[dict]:
    out = []
    for s_name, stub in stubs:
        net = stub.net.current if stub.net else None
        paid = stub.pay_date
        if not net or paid is None:
            continue
        covering = [
            (b_name, b)
            for b_name, b in statements
            if same_person(stub.employee, b.holder)
            and b.period_start
            and b.period_end
            and b.period_start <= paid <= b.period_end
        ]
        for b_name, b in covering:
            first, last = paid - timedelta(days=1), paid + timedelta(days=3)
            near = [t.deposit for t in b.txns if t.deposit and t.day and first <= t.day <= last]
            amount, when = money(net), f"{paid:%m/%d/%Y}"
            if any(abs(dep - net) < 0.015 for dep in near):
                status, msg = "pass", f"Net pay of {amount} on {when} appears as a deposit in {b_name}"
            elif near:
                status = "fail"
                msg = (
                    f"{s_name} shows net pay of {amount} on {when}, but {b_name} has a deposit of "
                    + ", ".join(money(dep) for dep in near)
                    + " around that date"
                )
            else:
                status = "fail"
                msg = f"{s_name} shows net pay of {amount} on {when}, but {b_name} has no deposit around that date"
            out.append(
                {
                    "check": "paycheck_deposit",
                    "status": status,
                    "message": msg,
                    "involved": [s_name, b_name],
                    "stub": s_name,
                    "statement": b_name,
                }
            )
    return out


def _lines(stub: PayStub) -> dict[str, tuple[float, float]]:
    """(this period, year to date) for gross and net, where both were read."""
    out = {}
    for key in ("gross", "net"):
        item = getattr(stub, key)
        if item and item.current is not None and item.ytd is not None:
            out[key] = (item.current, item.ytd)
    return out


def consecutive_stubs(stubs: list[tuple[str, PayStub]]) -> list[dict]:
    """Last period's YTD plus this period's pay must equal this period's YTD."""
    usable = sorted(
        ((n, s, s.pay_date, _lines(s)) for n, s in stubs if s.pay_date is not None and s.employee and _lines(s)),
        key=lambda u: u[2],
    )
    out = []
    for i, (an, a, da, la) in enumerate(usable):
        for bn, b, db, lb in usable[i + 1 :]:
            if not same_person(a.employee, b.employee) or (a.ein and b.ein and a.ein != b.ein):
                continue
            when_a, when_b = f"{da:%m/%d/%Y}", f"{db:%m/%d/%Y}"
            if da == db:
                diff = [k for k in la if k in lb and abs(la[k][0] - lb[k][0]) > TOL]
                if diff:
                    out.append(
                        {
                            "check": "duplicate_paycheck",
                            "status": "fail",
                            "involved": [an, bn],
                            "message": f"{an} and {bn} are both for the {when_a} paycheck but show different "
                            f"{' and '.join(diff)} pay ({money(la[diff[0]][0])} vs "
                            f"{money(lb[diff[0]][0])}); at least one was altered",
                        }
                    )
                continue
            if da.year != db.year:
                continue  # YTD resets in January
            lo, hi = GAP_DAYS.get(b.pay_frequency or a.pay_frequency or "", (0, 0))
            next_one = lo <= (db - da).days <= hi
            bad = []
            for k in [k for k in ("gross", "net") if k in la and k in lb]:
                expected = round(la[k][1] + lb[k][0], 2)
                shown = lb[k][1]
                if (next_one and abs(shown - expected) > TOL) or (not next_one and shown + TOL < expected):
                    bad.append((k, expected, shown))
            if bad:
                k, expected, shown = bad[0]
                rel = "equal" if next_one else "be at least"
                out.append(
                    {
                        "check": "ytd_chain",
                        "status": "fail",
                        "involved": [an, bn],
                        "message": f"{an} ({when_a}) and {bn} ({when_b}) don't agree: year-to-date {k} pay "
                        f"should {rel} {money(la[k][1])} + {money(lb[k][0])} = "
                        f"{money(expected)}, but {bn} shows {money(shown)}; one of them was altered",
                    }
                )
            elif next_one:
                out.append(
                    {
                        "check": "ytd_chain",
                        "status": "pass",
                        "involved": [an, bn],
                        "message": f"{an} and {bn} agree: year-to-date totals on {when_b} equal the previous "
                        "totals plus this period's pay",
                    }
                )
    return out


def run_all(stubs: list[tuple[str, PayStub]], statements: list[tuple[str, BankStatement]]) -> list[dict]:
    return consecutive_stubs(stubs) + paychecks_vs_deposits(stubs, statements)