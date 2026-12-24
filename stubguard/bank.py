"""Bank statement parsing and checks."""

from __future__ import annotations

import contextlib
import itertools
import re
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

from .extract import DATE_RE, group_lines, parse_date, parse_number, split_segments, visible_words
from .models import Finding, Word

TOL = 0.015
SUMMARY = {
    "opening": ("beginning balance", "opening balance", "previous balance"),
    "deposits": ("total deposits", "deposits and credits", "total credits"),
    "withdrawals": ("total withdrawals", "withdrawals and debits", "total debits"),
    "closing": ("ending balance", "closing balance", "new balance"),
}


@dataclass
class Txn:
    day: date | None
    desc: str
    withdrawal: float | None
    deposit: float | None
    balance: float | None
    boxes: dict = field(default_factory=dict)  # column -> [x0, top, x1, bottom]


@dataclass
class BankStatement:
    bank: str | None = None
    holder: str | None = None
    period_start: date | None = None
    period_end: date | None = None
    opening: float | None = None
    deposits: float | None = None
    withdrawals: float | None = None
    closing: float | None = None
    txns: list[Txn] = field(default_factory=list)
    summary_boxes: dict = field(default_factory=dict)
    extraction_method: str = "text-layer"

    def to_dict(self) -> dict:
        d = asdict(self)
        for k in ("period_start", "period_end"):
            d[k] = d[k].isoformat() if d[k] else None
        for t in d["txns"]:
            t["day"] = t["day"].isoformat() if t["day"] else None
        return d


def looks_like_bank_statement(words: list[Word]) -> bool:
    text = " ".join(w.text for w in words).lower()
    return "statement period" in text and any(k in text for k in SUMMARY["opening"] + SUMMARY["closing"])


def _box(w: Word) -> list[float]:
    return [round(w.x0, 1), round(w.top, 1), round(w.x1, 1), round(w.bottom, 1)]


def parse_statement(words: list[Word], method: str = "text-layer") -> BankStatement:
    st = BankStatement(extraction_method=method)
    lines = group_lines(visible_words(words))
    cols: dict[str, float] = {}
    width = max((w.x1 for w in words), default=600)
    tol = width * 0.025
    if lines:
        st.bank = " ".join(w.text for w in lines[0] if w.x0 < width * 0.5)
    for line in lines[1:5]:  # holder name: first left-side line without digits
        seg = split_segments(line)[0]
        name = " ".join(w.text for w in seg)
        if seg[0].x0 < width * 0.3 and not re.search(r"\d", name) and 2 <= len(name.split()) <= 4:
            st.holder = name
            break

    for line in lines:
        text = " ".join(w.text for w in line)
        low = text.lower()
        m = re.search(r"statement period\s*:?\s*" + DATE_RE + r"\s*(?:-|to|through)\s*" + DATE_RE, low)
        if m:
            st.period_start, st.period_end = parse_date(m.group(1)), parse_date(m.group(2))
        if {"withdrawals", "deposits", "balance"} <= {w.text.lower() for w in line}:
            for w in line:
                key = {"withdrawals": "wd", "deposits": "dep", "balance": "bal"}.get(w.text.lower())
                if key:
                    cols[key] = w.x1
            continue
        nums = [(w, parse_number(w.text)) for w in line if parse_number(w.text) is not None and "." in w.text]
        for key, labels in SUMMARY.items():
            if nums and any(low.startswith(lab) for lab in labels):
                setattr(st, key, nums[-1][1])
                st.summary_boxes[key] = _box(nums[-1][0])
        if cols and nums and re.fullmatch(r"\d{1,2}/\d{1,2}", line[0].text):
            vals = {}
            boxes = {}
            for w, v in nums:
                key = min(cols, key=lambda k: abs(cols[k] - w.x1))
                if abs(cols[key] - w.x1) <= tol:
                    vals[key], boxes[key] = v, _box(w)
            desc = " ".join(w.text for w in line[1:] if parse_number(w.text) is None)
            day = None
            if st.period_end:
                mo, dd = map(int, line[0].text.split("/"))
                yr = st.period_end.year if mo <= st.period_end.month or not st.period_start else st.period_start.year
                with contextlib.suppress(ValueError):
                    day = date(yr, mo, dd)
            st.txns.append(Txn(day, desc, vals.get("wd"), vals.get("dep"), vals.get("bal"), boxes))
    return st


def _f(cid, status, weight, msg, **detail) -> Finding:
    return Finding(cid, "bank", status, weight, msg, detail)


def run_bank_rules(st: BankStatement) -> list[Finding]:
    out = []
    money = lambda v: f"${v:,.2f}"
    o, dep, wd, c = st.opening, st.deposits, st.withdrawals, st.closing

    if o is None or dep is None or wd is None or c is None:
        out.append(_f("bank.summary_equation", "skip", 0.0, "Summary totals not found"))
    elif abs(o + dep - wd - c) <= TOL:
        out.append(
            _f("bank.summary_equation", "pass", 0.9, "Beginning balance + deposits - withdrawals = ending balance")
        )
    else:
        out.append(
            _f(
                "bank.summary_equation",
                "fail",
                0.9,
                f"{money(o)} + {money(dep)} - {money(wd)} = {money(o + dep - wd)}, but the ending "
                f"balance shows {money(c)}",
                boxes=[st.summary_boxes.get("closing")],
            )
        )

    rows = [(t, t.balance) for t in st.txns if t.balance is not None]
    if not rows or o is None:
        out.append(_f("bank.running_balance", "skip", 0.0, "Transactions not found"))
    else:
        prev, broken = o, []
        for t, bal in rows:
            expected = round(prev + (t.deposit or 0) - (t.withdrawal or 0), 2)
            if abs(expected - bal) > TOL:
                broken.append((t, expected))
            prev = bal
        if broken:
            t, exp = broken[0]
            amount_box = t.boxes.get("dep") or t.boxes.get("wd")
            out.append(
                _f(
                    "bank.running_balance",
                    "fail",
                    0.95,
                    f"The running balance breaks on {t.day:%m/%d} ({t.desc[:40]}): the previous balance "
                    f"plus this transaction is {money(exp)}, but the row shows {money(t.balance)}",
                    rows=len(broken),
                    boxes=[b for b in (amount_box, t.boxes.get("bal")) if b],
                )
            )
        else:
            out.append(_f("bank.running_balance", "pass", 0.95, f"All {len(rows)} running balances reconcile"))

    if st.txns and dep is not None and wd is not None:
        sd = round(sum(t.deposit or 0 for t in st.txns), 2)
        sw = round(sum(t.withdrawal or 0 for t in st.txns), 2)
        bad = []
        if abs(sd - dep) > TOL:
            bad.append(f"deposits add up to {money(sd)} but the total shows {money(dep)}")
        if abs(sw - wd) > TOL:
            bad.append(f"withdrawals add up to {money(sw)} but the total shows {money(wd)}")
        if bad:
            out.append(
                _f(
                    "bank.totals",
                    "fail",
                    0.85,
                    "Totals don't match the transactions: " + "; ".join(bad),
                    boxes=[b for k, b in st.summary_boxes.items() if k in ("deposits", "withdrawals")],
                )
            )
        else:
            out.append(_f("bank.totals", "pass", 0.85, "Deposit and withdrawal totals match the transactions"))

    if rows and c is not None:
        last_balance = rows[-1][1]
        if abs(last_balance - c) <= TOL:
            out.append(_f("bank.ending_matches_last_row", "pass", 0.8, "Ending balance matches the last transaction"))
        else:
            out.append(
                _f(
                    "bank.ending_matches_last_row",
                    "fail",
                    0.8,
                    f"The last transaction leaves {money(last_balance)}, but the ending balance is {money(c)}",
                    boxes=[st.summary_boxes.get("closing")],
                )
            )

    days = [t.day for t in st.txns if t.day]
    if days and st.period_start and st.period_end:
        outside = [d for d in days if not st.period_start <= d <= st.period_end]
        unsorted = any(b < a for a, b in itertools.pairwise(days))
        if outside or unsorted:
            why = []
            if outside:
                why.append(f"{len(outside)} transaction(s) fall outside the statement period")
            if unsorted:
                why.append("transactions are out of date order")
            out.append(_f("bank.dates", "fail", 0.6, "Date problems: " + "; ".join(why)))
        else:
            out.append(_f("bank.dates", "pass", 0.6, "Transaction dates are in order and inside the period"))
    for f in out:
        if "boxes" in f.detail:
            f.detail["boxes"] = [b for b in f.detail["boxes"] if b]
    return out


def analyze_statement(path: Path, words: list[Word], method: str = "text-layer"):
    from .analyze import BANDS, heuristic_score, highlights
    from .forensics import run_forensics
    from .models import Report

    st = parse_statement(words, method)
    findings = run_bank_rules(st)
    f2, metrics = run_forensics(path, words, method)
    findings += f2
    heur = heuristic_score(findings)
    score = round(heur * 100)
    band = next(b for t, b in BANDS if score >= t)
    if not st.txns:
        band = "review" if band == "low" else band
        findings.append(
            Finding(
                "extraction.coverage",
                "extraction",
                "warn",
                0.0,
                "Couldn't read the transactions; review this statement manually",
                {},
            )
        )
    metrics.update(doc_type="bank_statement", transactions=len(st.txns), verification="skip")
    report = Report(str(path), score, band, findings, st, heur, None, metrics)
    metrics["highlights"] = highlights(report, words)
    metrics["coord_space"] = "image_pixels" if method == "ocr" else "pdf_points"
    return report