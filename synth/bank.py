"""Synthetic bank statements and forged versions."""

from __future__ import annotations

import calendar
import copy
import random
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from reportlab.lib.pagesizes import letter

from . import people
from .forge import BROWSER, EDITORS, build_overlay, incremental_replace, incremental_resave, set_meta
from .render import Page, money

BANKS = ["Harborview Community Bank", "Granite State Credit Union", "Pinecrest Savings Bank"]
BANK_PRODUCER = "eStatement Server 6.1"
STORES = [
    "FRESHMART",
    "QUICKSTOP FUEL",
    "CORNER PHARMACY",
    "VALUE GROCERS",
    "CITY TRANSIT",
    "HOME SUPPLY CO",
    "BURGER BARN",
    "BOOK NOOK",
]
W, H = letter


@dataclass
class Txn:
    day: date
    desc: str
    amount: float  # deposits positive, withdrawals negative
    balance: float = 0.0


@dataclass
class Statement:
    bank: str
    holder: str
    address: str
    account: str
    start: date
    end: date
    opening: float
    txns: list[Txn] = field(default_factory=list)

    @property
    def closing(self) -> float:
        return self.txns[-1].balance if self.txns else self.opening

    @property
    def deposits(self) -> float:
        return round(sum(t.amount for t in self.txns if t.amount > 0), 2)

    @property
    def withdrawals(self) -> float:
        return round(-sum(t.amount for t in self.txns if t.amount < 0), 2)

    def rebalance(self) -> None:
        bal = self.opening
        for t in self.txns:
            bal = round(bal + t.amount, 2)
            t.balance = bal


def simulate(
    rng: random.Random, year: int, month: int, paychecks: list | None = None, holder: str | None = None
) -> Statement:
    """paychecks: optional [(date, amount, employer)] to match a person's pay stubs."""
    last = calendar.monthrange(year, month)[1]
    start, end = date(year, month, 1), date(year, month, last)
    txns = []
    if paychecks:
        for day, amount, employer in paychecks:
            txns.append(Txn(day, f"DIRECT DEP {employer.upper().replace(',', '')[:22]} PAYROLL", amount))
    else:
        employer = people.employer(rng).upper().replace(",", "")[:22]
        net = round(rng.uniform(700, 2600), 2)
        d = start
        while d.weekday() != 4:
            d += timedelta(days=1)
        d += timedelta(days=7 * rng.randint(0, 1))
        while d <= end:  # biweekly paychecks
            txns.append(Txn(d, f"DIRECT DEP {employer} PAYROLL", round(net + rng.uniform(-40, 40), 2)))
            d += timedelta(days=14)
    txns.append(Txn(date(year, month, rng.randint(1, 3)), "ONLINE PMT RENT", -round(rng.uniform(700, 1900), 2)))
    txns.append(Txn(date(year, month, rng.randint(5, 12)), "CITY POWER AUTOPAY", -round(rng.uniform(45, 160), 2)))
    txns.append(Txn(date(year, month, rng.randint(13, 20)), "MOBILE WIRELESS AUTOPAY", -round(rng.uniform(35, 90), 2)))
    for _ in range(rng.randint(8, 14)):
        txns.append(
            Txn(
                date(year, month, rng.randint(1, last)),
                f"POS PURCHASE {rng.choice(STORES)}",
                -round(rng.uniform(4, 140), 2),
            )
        )
    for _ in range(rng.randint(0, 2)):
        txns.append(
            Txn(date(year, month, rng.randint(1, last)), "ATM WITHDRAWAL", -float(rng.choice([20, 40, 60, 100])))
        )
    txns.sort(key=lambda t: t.day)
    addr, _ = people.address(rng)
    st = Statement(
        rng.choice(BANKS),
        holder or people.person(rng),
        addr,
        f"XXXX-{rng.randint(1000, 9999)}",
        start,
        end,
        round(rng.uniform(300, 3500), 2),
        txns,
    )
    st.rebalance()
    return st


def render(st: Statement, overrides: dict | None = None):
    pg = Page(overrides)
    c = pg.c
    f, fb = "Helvetica", "Helvetica-Bold"
    fmt = lambda d: d.strftime("%m/%d/%Y")
    pg.text(40, 750, st.bank, fb, 14)
    pg.text(572, 750, "Account Statement", fb, 12, "right")
    pg.text(572, 736, f"Statement Period: {fmt(st.start)} - {fmt(st.end)}", f, 8.5, "right")
    pg.text(572, 724, f"Account: {st.account}", f, 8.5, "right")
    pg.text(40, 728, st.holder, fb, 9.5)
    pg.text(40, 716, st.address, f, 8.5)

    c.setFillColorRGB(0.93, 0.95, 0.97)
    c.rect(30, 630, W - 60, 70, fill=1, stroke=0)
    rows = [
        ("Beginning Balance", st.opening, "sum:opening"),
        ("Total Deposits", st.deposits, "sum:deposits"),
        ("Total Withdrawals", st.withdrawals, "sum:withdrawals"),
        ("Ending Balance", st.closing, "sum:closing"),
    ]
    for i, (label, val, key) in enumerate(rows):
        y = 684 - i * 15
        pg.text(40, y, label, fb if i == 3 else f, 9)
        pg.text(260, y, money(val), fb if i == 3 else f, 9, "right", key=key)

    y = 605
    cols = {"wd": 400, "dep": 480, "bal": 572}
    pg.text(40, y, "Date", fb, 8.5)
    pg.text(85, y, "Description", fb, 8.5)
    for k, lab in (("wd", "Withdrawals"), ("dep", "Deposits"), ("bal", "Balance")):
        pg.text(cols[k], y, lab, fb, 8.5, "right")
    c.setLineWidth(0.5)
    c.line(40, y - 4, 572, y - 4)
    y -= 16
    for i, t in enumerate(st.txns):
        pg.text(40, y, t.day.strftime("%m/%d"), f, 8.5)
        pg.text(85, y, t.desc, f, 8.5)
        if t.amount < 0:
            pg.text(cols["wd"], y, money(-t.amount), f, 8.5, "right", key=f"txn:{i}:wd")
        else:
            pg.text(cols["dep"], y, money(t.amount), f, 8.5, "right", key=f"txn:{i}:dep")
        pg.text(cols["bal"], y, money(t.balance), f, 8.5, "right", key=f"txn:{i}:bal")
        y -= 13
    pg.text(40, 60, "Questions about your account? Call the number on the back of your card.", f, 7.5)
    return pg.finish()


def _created(st: Statement, rng) -> datetime:
    return datetime.combine(st.end, datetime.min.time()) + timedelta(days=rng.randint(1, 4))


def make_genuine(rng: random.Random, year: int, month: int):
    st = simulate(rng, year, month)
    pdf, _ = render(st)
    when = _created(st, rng)
    roll = rng.random()
    if roll < 0.6:
        variant, pdf = "bank_download", set_meta(pdf, BANK_PRODUCER, BANK_PRODUCER, when)
    elif roll < 0.85:
        prod, cre = rng.choice(BROWSER)
        variant, pdf = "browser_print", set_meta(pdf, prod, cre, when + timedelta(days=rng.randint(1, 40)))
    else:
        pdf = set_meta(pdf, BANK_PRODUCER, BANK_PRODUCER, when)
        variant, pdf = "benign_resave", incremental_resave(pdf, rng.choice(EDITORS), when + timedelta(days=9))
    return pdf, {"label": 0, "kind": "bank_genuine", "variant": variant}


def forge_deposit_overlay(rng: random.Random, year: int, month: int):
    """Retype one paycheck deposit without fixing the balances."""
    st = simulate(rng, year, month)
    pdf, pos = render(st)
    when = _created(st, rng)
    pdf = set_meta(pdf, BANK_PRODUCER, BANK_PRODUCER, when)
    i = next(i for i, t in enumerate(st.txns) if "PAYROLL" in t.desc)
    new = round(st.txns[i].amount * rng.uniform(0.45, 0.8), 2)
    overlay = build_overlay([(pos[f"txn:{i}:dep"], money(new))], rng, match_font=rng.random() < 0.6)
    pdf = incremental_resave(pdf, rng.choice(EDITORS), when + timedelta(days=rng.randint(2, 30)), overlay)
    return pdf, {"label": 1, "kind": "bank_overlay", "variant": "lowered_deposit"}


def forge_clean_edit(rng: random.Random, year: int, month: int):
    """Lower or delete a paycheck deposit and recompute every balance, like a careful forger."""
    st = simulate(rng, year, month)
    pdf, _ = render(st)
    when = _created(st, rng)
    pdf = set_meta(pdf, BANK_PRODUCER, BANK_PRODUCER, when)
    e = copy.deepcopy(st)
    i = next(i for i, t in enumerate(e.txns) if "PAYROLL" in t.desc)
    if rng.random() < 0.5:
        e.txns.pop(i)
        variant = "removed_deposit"
    else:
        e.txns[i].amount = round(e.txns[i].amount * rng.uniform(0.45, 0.8), 2)
        variant = "lowered_deposit"
    e.rebalance()
    edited, _ = render(e)
    if rng.random() < 0.5:
        out = incremental_replace(pdf, edited, rng.choice(EDITORS), when + timedelta(days=rng.randint(2, 30)))
        variant += "_with_history"
    else:
        prod, cre = rng.choice(BROWSER)
        out = set_meta(edited, prod, cre, when + timedelta(days=rng.randint(2, 30)))
        variant += "_flattened"
    return out, {"label": 1, "kind": "bank_clean_edit", "variant": variant}