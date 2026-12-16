"""Checks across one applicant's documents: do pay stub paychecks show up as deposits?"""
from __future__ import annotations

import re
from datetime import timedelta

from .bank import BankStatement
from .models import PayStub


def same_person(a: str | None, b: str | None) -> bool:
    """First and last name match, ignoring case and middle initials."""
    def key(n):
        parts = [p for p in re.sub(r"[^a-z ]", " ", n.lower()).split() if len(p) > 1]
        return (parts[0], parts[-1]) if len(parts) >= 2 else None
    return bool(a and b and key(a) and key(a) == key(b))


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
            amount = f"${stub.net.current:,.2f}"
            when = f"{stub.pay_date:%m/%d/%Y}"
            if any(abs(t.deposit - stub.net.current) < 0.015 for t in near):
                out.append({"status": "pass", "stub": s_name, "statement": b_name,
                            "message": f"Net pay of {amount} on {when} appears as a deposit in {b_name}"})
            elif near:
                shown = ", ".join(f"${t.deposit:,.2f}" for t in near)
                out.append({"status": "fail", "stub": s_name, "statement": b_name,
                            "message": f"{s_name} shows net pay of {amount} on {when}, but {b_name} has "
                                       f"a deposit of {shown} around that date"})
            else:
                out.append({"status": "fail", "stub": s_name, "statement": b_name,
                            "message": f"{s_name} shows net pay of {amount} on {when}, but {b_name} has "
                                       "no deposit around that date"})
    return out