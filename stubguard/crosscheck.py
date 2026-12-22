"""Checks across one person's documents: pay stubs against each other and against bank deposits."""
from __future__ import annotations

import re
from datetime import timedelta

from .bank import BankStatement
from .models import PayStub

TOL = 0.02
GAP_DAYS = {"weekly": (5, 9), "biweekly": (12, 16), "semimonthly": (12, 19), "monthly": (26, 35)}


def same_person(a: str | None, b: str | None) -> bool:
    """First and last name match, ignoring case and middle initials."""
    def key(n):
        parts = [p for p in re.sub(r"[^a-z ]", " ", n.lower()).split() if len(p) > 1]
        return (parts[0], parts[-1]) if len(parts) >= 2 else None
    return bool(a and b and key(a) and key(a) == key(b))


def money(v: float) -> str:
    return f"${v:,.2f}"


def paychecks_vs_deposits(stubs: list[tuple[str, PayStub]],
                          statements: list[tuple[str, BankStatement]]) -> list[dict]:
    out = []
    for s_name, stub in stubs:
        if not (stub.net and stub.net.current and stub.pay_date):
            continue
        covering = [(b_name, b) for b_name, b in statements
                    if same_person(stub.employee, b.holder) and b.period_start and b.period_end
                    and b.period_start <= stub.pay_date <= b.period_end]
        for b_name, b in covering:
            window = (stub.pay_date - timedelta(days=1), stub.pay_date + timedelta(days=3))
            near = [t for t in b.txns if t.deposit and t.day and window[0] <= t.day <= window[1]]
            amount, when = money(stub.net.current), f"{stub.pay_date:%m/%d/%Y}"
            if any(abs(t.deposit - stub.net.current) < 0.015 for t in near):
                status, msg = "pass", f"Net pay of {amount} on {when} appears as a deposit in {b_name}"
            elif near:
                status = "fail"
                msg = (f"{s_name} shows net pay of {amount} on {when}, but {b_name} has a deposit of "
                       + ", ".join(money(t.deposit) for t in near) + " around that date")
            else:
                status = "fail"
                msg = f"{s_name} shows net pay of {amount} on {when}, but {b_name} has no deposit around that date"
            out.append({"check": "paycheck_deposit", "status": status, "message": msg,
                        "involved": [s_name, b_name], "stub": s_name, "statement": b_name})
    return out


def _lines(stub: PayStub) -> dict:
    return {k: getattr(stub, k) for k in ("gross", "net") if getattr(stub, k) and getattr(stub, k).ytd is not None}


def consecutive_stubs(stubs: list[tuple[str, PayStub]]) -> list[dict]:
    """Last period's YTD plus this period's pay must equal this period's YTD."""
    usable = [(n, s) for n, s in stubs if s.pay_date and s.employee and _lines(s)]
    out, seen = [], set()
    for i, (an, a) in enumerate(usable):
        for bn, b in usable[i + 1:]:
            if not same_person(a.employee, b.employee) or (a.ein and b.ein and a.ein != b.ein):
                continue
            if a.pay_date > b.pay_date:
                (an, a), (bn, b) = (bn, b), (an, a)
            key = (an, bn)
            if key in seen:
                continue
            seen.add(key)
            when_a, when_b = f"{a.pay_date:%m/%d/%Y}", f"{b.pay_date:%m/%d/%Y}"
            la, lb = _lines(a), _lines(b)

            if a.pay_date == b.pay_date:
                diff = [k for k in la if k in lb and abs(la[k].current - lb[k].current) > TOL]
                if diff:
                    out.append({"check": "duplicate_paycheck", "status": "fail", "involved": [an, bn],
                                "message": f"{an} and {bn} are both for the {when_a} paycheck but show different "
                                           f"{' and '.join(diff)} pay ({money(la[diff[0]].current)} vs "
                                           f"{money(lb[diff[0]].current)}); at least one was altered"})
                continue
            if a.pay_date.year != b.pay_date.year:
                continue                                   # YTD resets in January
            lo, hi = GAP_DAYS.get(b.pay_frequency or a.pay_frequency or "", (0, 0))
            next_one = lo <= (b.pay_date - a.pay_date).days <= hi
            bad = []
            for k in [k for k in ("gross", "net") if k in la and k in lb]:
                expected = round(la[k].ytd + lb[k].current, 2)
                if next_one and abs(lb[k].ytd - expected) > TOL:
                    bad.append((k, expected, lb[k].ytd))
                elif not next_one and lb[k].ytd + TOL < expected:   # stubs in between only add to YTD
                    bad.append((k, expected, lb[k].ytd))
            if bad:
                k, expected, shown = bad[0]
                rel = "equal" if next_one else "be at least"
                out.append({"check": "ytd_chain", "status": "fail", "involved": [an, bn],
                            "message": f"{an} ({when_a}) and {bn} ({when_b}) don't agree: year-to-date {k} pay "
                                       f"should {rel} {money(la[k].ytd)} + {money(lb[k].current)} = "
                                       f"{money(expected)}, but {bn} shows {money(shown)}; one of them was altered"})
            elif next_one:
                out.append({"check": "ytd_chain", "status": "pass", "involved": [an, bn],
                            "message": f"{an} and {bn} agree: year-to-date totals on {when_b} equal the previous "
                                       "totals plus this period's pay"})
    return out


def run_all(stubs: list[tuple[str, PayStub]], statements: list[tuple[str, BankStatement]]) -> list[dict]:
    return consecutive_stubs(stubs) + paychecks_vs_deposits(stubs, statements)
