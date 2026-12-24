"""Forgery simulator and genuine variants for the synthetic dataset."""

from __future__ import annotations

import copy
import io
import random
from datetime import datetime, timedelta

import pikepdf
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from stubguard import constants as C

from . import people
from .payroll import Line, Profile, StubData, random_profile, schedule, simulate
from .render import Pos, money, render, text_width

SUBJECT = "Synthetic sample - StubGuard research dataset - not a real document"
TEMPLATES = "ABC"  # layouts used for training; D and E are held out for testing
PAYROLL_PRODUCER = {
    "D": "Paystream Payroll 3.4",
    "E": "Ledger Systems 9.1",
    "A": "PayrollPro Engine 4.2",
    "B": "Ledgerline Payroll 11.0",
    "C": "ClearPay Reports 2.7",
}
BROWSER = [
    ("Skia/PDF m131", "Mozilla/5.0 (Windows NT 10.0) Chrome/131.0"),
    ("Skia/PDF m128", "Mozilla/5.0 (Macintosh) Chrome/128.0"),
    ("macOS Version 15.1 Quartz PDFContext", "Safari"),
]
EDITORS = [
    "Adobe Acrobat Pro 24.4",
    "iLovePDF",
    "Smallpdf",
    "Sejda PDF Desktop",
    "PDFescape",
    "Foxit PDF Editor 13.1",
    "DocHub",
    "PDF-XChange Editor 10",
]
AI_TOOL_PRODUCERS = [
    ("Skia/PDF m131", "Mozilla/5.0 Chrome/131.0"),
    ("Microsoft® Word for Microsoft 365", ""),
    ("Canva", "Canva"),
    ("", ""),
    ("LibreOffice 24.8", "Writer"),
]


def pdf_date(dt: datetime) -> str:
    return dt.strftime("D:%Y%m%d%H%M%S")


def set_meta(pdf: bytes, producer: str, creator: str, created: datetime, modified: datetime | None = None) -> bytes:
    """Rewrite PDF metadata with a full save."""
    src = pikepdf.open(io.BytesIO(pdf))
    with src:
        src.docinfo["/Producer"] = producer
        src.docinfo["/Creator"] = creator
        src.docinfo["/Subject"] = SUBJECT
        src.docinfo["/CreationDate"] = pdf_date(created)
        src.docinfo["/ModDate"] = pdf_date(modified or created)
        if "/Author" in src.docinfo:
            del src.docinfo["/Author"]
        out = io.BytesIO()
        src.save(out, deterministic_id=False)
    return out.getvalue()


def strip_meta(pdf: bytes) -> bytes:
    """Remove document info, as some portals and privacy tools do."""
    with pikepdf.open(io.BytesIO(pdf)) as src:
        for k in list(src.docinfo.keys()):
            if k != "/Subject":
                del src.docinfo[k]
        out = io.BytesIO()
        src.save(out)
    return out.getvalue()


def incremental_resave(pdf: bytes, producer: str, modified: datetime, overlay: bytes | None = None) -> bytes:
    """Append an incremental save, optionally stamping an overlay on page 1."""
    writer = PdfWriter(io.BytesIO(pdf), incremental=True)
    if overlay is not None:
        writer.pages[0].merge_page(PdfReader(io.BytesIO(overlay)).pages[0])
    writer.add_metadata({"/Producer": producer, "/ModDate": pdf_date(modified)})
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def spoofable(rng: random.Random, tpl: str, choices, p_spoof: float) -> tuple[str, str]:
    """Sometimes copy the payroll producer, like a careful forger would."""
    if rng.random() < p_spoof:
        return PAYROLL_PRODUCER[tpl], PAYROLL_PRODUCER[tpl]
    return rng.choice(choices)


def incremental_replace(pdf: bytes, edited: bytes, producer: str, modified: datetime) -> bytes:
    """Swap page content in an incremental save; the old revision stays in the file."""
    writer = PdfWriter(io.BytesIO(pdf), incremental=True)
    newp = PdfReader(io.BytesIO(edited)).pages[0]
    writer.pages[0][NameObject("/Resources")] = newp["/Resources"].clone(writer)
    writer.pages[0].replace_contents(newp.get_contents())
    writer.add_metadata({"/Producer": producer, "/ModDate": pdf_date(modified)})
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def build_overlay(edits: list[tuple[Pos, str]], rng: random.Random, match_font: bool) -> bytes:
    """White box over each old value, new value typed on top."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    alt = {
        "Helvetica": "Times-Roman",
        "Times-Roman": "Helvetica",
        "Courier": "Helvetica",
        "Helvetica-Bold": "Times-Bold",
        "Times-Bold": "Helvetica-Bold",
        "Courier-Bold": "Helvetica-Bold",
    }
    misalign = 0.0 if rng.random() < 0.55 else rng.uniform(1.5, 4.5) * rng.choice([-1, 1])
    size_delta = 0.0 if rng.random() < 0.6 else rng.choice([-1.0, -0.5, 0.5, 1.0])
    for pos, new_text in edits:
        old_w = text_width(pos.text, pos.font, pos.size)
        new_font = pos.font if match_font else alt.get(pos.font, "Helvetica")
        new_size = pos.size + size_delta
        new_w = text_width(new_text, new_font, new_size)
        box_w = max(old_w, new_w) + 3
        c.setFillColorRGB(1, 1, 1)
        c.rect(pos.x - box_w + 1, pos.y - 2.5, box_w + 1, pos.size + 3.5, fill=1, stroke=0)
        c.setFillColorRGB(0, 0, 0)
        c.setFont(new_font, new_size)
        c.drawRightString(pos.x + misalign, pos.y, new_text)
    c.showPage()
    c.save()
    return buf.getvalue()


def edit_factor(rng: random.Random) -> tuple[float, str]:
    """Benefits fraud usually lowers income; loan and rental fraud raises it."""
    if rng.random() < 0.55:
        return rng.uniform(0.45, 0.8), "down"
    return rng.uniform(1.25, 2.2), "up"


def truth(d: StubData) -> dict:
    """What the employer's payroll system actually paid."""
    return {
        "ein": d.profile.ein,
        "employer": d.profile.employer,
        "employee_id": d.profile.employee_id,
        "pay_date": d.pay_date.isoformat(),
        "gross": d.gross.current,
        "net": d.net.current,
    }


def make_genuine(rng: random.Random, year: int, max_date) -> tuple[bytes, dict]:
    prof = random_profile(rng)
    d = _sim_in_range(prof, year, rng, max_date)
    tpl = rng.choice(TEMPLATES)
    pdf, _ = render(d, tpl)
    created = datetime.combine(d.pay_date, datetime.min.time()) - timedelta(hours=rng.randint(10, 60))
    roll = rng.random()
    if roll < 0.55:
        variant = "payroll_export"
        pdf = set_meta(pdf, PAYROLL_PRODUCER[tpl], PAYROLL_PRODUCER[tpl], created)
    elif roll < 0.78:
        variant = "browser_print"
        prod, cre = rng.choice(BROWSER)
        printed = created + timedelta(days=rng.randint(1, 120))
        pdf = set_meta(pdf, prod, cre, printed)
    elif roll < 0.90:
        variant = "benign_resave"  # e.g. applicant merged/compressed it
        pdf = set_meta(pdf, PAYROLL_PRODUCER[tpl], PAYROLL_PRODUCER[tpl], created)
        pdf = incremental_resave(pdf, rng.choice(EDITORS), created + timedelta(days=rng.randint(1, 90)))
    else:
        variant = "metadata_stripped"  # see docs/RED_TEAM.md
        pdf = strip_meta(set_meta(pdf, PAYROLL_PRODUCER[tpl], PAYROLL_PRODUCER[tpl], created))
    return pdf, {"label": 0, "kind": "genuine", "variant": variant, "template": tpl, "truth": truth(d)}


def _sim_in_range(prof: Profile, year: int, rng, max_date, salary_override=None) -> StubData:
    sched = schedule(year, prof.frequency, prof.pay_lag_days)
    valid = [i + 1 for i, (_, _, p) in enumerate(sched) if p <= max_date and i + 1 >= prof.hire_period]
    if not valid:
        prof.hire_period = 1
        valid = [i + 1 for i, (_, _, p) in enumerate(sched) if p <= max_date] or [1]
    return simulate(prof, year, rng.choice(valid), rng, salary_override)


def _base_for_edit(rng, year, max_date):
    prof = random_profile(rng)
    d = _sim_in_range(prof, year, rng, max_date)
    tpl = rng.choice(TEMPLATES)
    pdf, pos = render(d, tpl)
    created = datetime.combine(d.pay_date, datetime.min.time()) - timedelta(hours=rng.randint(10, 60))
    pdf = set_meta(pdf, PAYROLL_PRODUCER[tpl], PAYROLL_PRODUCER[tpl], created)
    return d, tpl, pdf, pos, created


def forge_overlay_net(rng, year, max_date):
    d, tpl, pdf, pos, created = _base_for_edit(rng, year, max_date)
    factor, direction = edit_factor(rng)
    edits = [(pos["net:current"], money(round(d.net.current * factor, 2)))]
    if rng.random() < 0.3:
        edits.append((pos["net:ytd"], money(round(d.net.ytd + d.net.current * (factor - 1), 2))))
    overlay = build_overlay(edits, rng, match_font=rng.random() < 0.5)
    pdf = incremental_resave(pdf, rng.choice(EDITORS), created + timedelta(days=rng.randint(1, 60)), overlay)
    return pdf, {"label": 1, "kind": "overlay_net", "template": tpl, "direction": direction, "truth": truth(d)}


def forge_overlay_consistent(rng, year, max_date):
    d, tpl, pdf, pos, created = _base_for_edit(rng, year, max_date)
    f, direction = edit_factor(rng)
    edits = []
    e0 = d.earnings[0]
    new_e0 = round(e0.current * f, 2)
    if e0.rate and rng.random() < 0.5:  # also fix hours so hours x rate matches
        new_hours = round(new_e0 / e0.rate * 4) / 4
        new_e0 = round(e0.rate * new_hours, 2)
        edits.append((pos["earn:0:hours"], f"{new_hours:.2f}"))
    delta = round(new_e0 - e0.current, 2)
    edits.append((pos["earn:0:current"], money(new_e0)))
    new_gross = round(d.gross.current + delta, 2)
    edits.append((pos["gross:current"], money(new_gross)))
    edits.append((pos["net:current"], money(round(new_gross - d.total_ded.current, 2))))
    if rng.random() < 0.4:  # also bump the YTDs
        edits.append((pos["gross:ytd"], money(round(d.gross.ytd + delta, 2))))
        edits.append((pos["net:ytd"], money(round(d.net.ytd + delta, 2))))
        edits.append((pos["earn:0:ytd"], money(round(e0.ytd + delta, 2))))
    overlay = build_overlay(edits, rng, match_font=rng.random() < 0.7)
    pdf = incremental_resave(pdf, rng.choice(EDITORS), created + timedelta(days=rng.randint(1, 60)), overlay)
    return pdf, {"label": 1, "kind": "overlay_consistent", "template": tpl, "direction": direction, "truth": truth(d)}


def forge_clean_edit(rng, year, max_date):
    d, tpl, pdf, _pos, created = _base_for_edit(rng, year, max_date)
    e = copy.deepcopy(d)
    f, direction = edit_factor(rng)
    keys = ["net:current"]
    if rng.random() < 0.5:  # change earnings + gross + net consistently
        delta = round(e.earnings[0].current * (f - 1), 2)
        e.earnings[0].current = round(e.earnings[0].current + delta, 2)
        e.gross.current = round(e.gross.current + delta, 2)
        e.net.current = round(e.gross.current - e.total_ded.current, 2)
        keys += ["earn:0:current", "gross:current"]
    else:
        e.net.current = round(e.net.current * f, 2)
    sub = {"Helvetica": "Arial", "Times-Roman": "Helvetica", "Courier": "Helvetica"}
    fam = {"A": "Helvetica", "B": "Times-Roman", "C": "Courier", "D": "Helvetica", "E": "Times-Roman"}[tpl]
    font = None if rng.random() < 0.55 else sub[fam] if fam != "Helvetica" else "Times-Roman"
    dx = 0.0 if rng.random() < 0.6 else rng.uniform(1.5, 4.0) * rng.choice([-1, 1])
    ds = 0.0 if rng.random() < 0.7 else rng.choice([-0.5, 0.5, 1.0])
    edited, _ = render(e, tpl, dict.fromkeys(keys, (font, dx, ds)))
    when = created + timedelta(days=rng.randint(1, 60))
    if rng.random() < 0.5:
        out = incremental_replace(pdf, edited, rng.choice(EDITORS), when)
        variant = "with_history"
    else:  # "print to PDF" afterwards flattens history
        prod, cre = spoofable(rng, tpl, BROWSER, p_spoof=0.3)
        out = set_meta(edited, prod, cre, when)
        variant = "flattened"
    return out, {
        "label": 1,
        "kind": "clean_edit",
        "variant": variant,
        "template": tpl,
        "direction": direction,
        "truth": truth(d),
    }


def forge_regen_naive(rng, year, max_date):
    """Inconsistent stub, like a quick AI-generated one."""
    prof = random_profile(rng)
    d = _sim_in_range(prof, year, rng, max_date)
    d = copy.deepcopy(d)
    gross = round(rng.uniform(1800, 6500), 2)
    if prof.pay_type == "hourly":
        hours = round(rng.uniform(60, 90) * 4) / 4
        rate = round(gross / hours, 2)
        amt = round(rate * hours, 2) if rng.random() < 0.5 else gross
        d.earnings = [Line("regular", amt, 0, rate, hours)]
        gross = amt
    else:
        d.earnings = [Line("salary", gross, 0)]
    pct = lambda exact, lo, hi: exact if rng.random() < 0.4 else rng.uniform(lo, hi)
    vals = {
        "fit": gross * rng.uniform(0.08, 0.2),
        "ss": gross * pct(C.SS_RATE, 0.045, 0.08),
        "medicare": gross * pct(C.MEDICARE_RATE, 0.009, 0.025),
    }
    if prof.state not in C.NO_WAGE_TAX_STATES or rng.random() < 0.5:
        vals["sit"] = gross * rng.uniform(0.02, 0.06)
    if rng.random() < 0.4:
        vals["health"] = rng.uniform(40, 220)
    ded = [Line(k, round(v, 2), 0) for k, v in vals.items()]
    total = round(sum(x.current for x in ded), 2)
    if rng.random() < 0.3:
        total = round(total + rng.uniform(-80, 80), 2)
    net = round(gross - total, 2) if rng.random() < 0.75 else round(gross - total + rng.uniform(-150, 150), 2)
    # YTD = current * k, often wrong for the date
    n_true = d.period_no
    k = n_true if rng.random() < 0.3 else rng.randint(1, 26)
    for ln in d.earnings + ded:
        ln.ytd = round(ln.current * k, 2)
    d.deductions = ded
    d.gross = Line("gross", gross, round(gross * k, 2))
    d.total_ded = Line("total_ded", total, round(total * k, 2))
    d.net = Line("net", net, round(net * k, 2))
    if rng.random() < 0.35:  # broken dates
        start = d.period_start + timedelta(days=rng.randint(-5, 5))
        d.period_start = start
        d.period_end = start + timedelta(days=rng.choice([9, 12, 15, 20, 30]))
        d.pay_date = d.period_end + timedelta(days=rng.randint(0, 10))
    if rng.random() < 0.2:
        prof.ein = people.ein(rng, valid=False)
    tpl = rng.choice(TEMPLATES)
    pdf, _ = render(d, tpl)
    prod, cre = spoofable(rng, tpl, AI_TOOL_PRODUCERS, p_spoof=0.2)
    when = datetime.combine(d.pay_date, datetime.min.time()) + timedelta(days=rng.randint(1, 200))
    pdf = set_meta(pdf, prod, cre, when)
    return pdf, {"label": 1, "kind": "regen_naive", "template": tpl, "direction": "n/a", "truth": None}


def forge_regen_careful(rng, year, max_date):
    """Correct payroll math at a fake salary. Hard to catch from content alone."""
    prof = random_profile(rng)
    prof.pay_type = "salary"
    direction = "down" if rng.random() < 0.55 else "up"
    mult = rng.uniform(0.5, 0.75) if direction == "down" else rng.uniform(1.4, 2.0)
    state = rng.getstate()
    real = _sim_in_range(copy.deepcopy(prof), year, rng, max_date)  # what was really paid
    rng.setstate(state)
    d = _sim_in_range(prof, year, rng, max_date, salary_override=prof.annual_salary * mult)
    real_truth = truth(real)
    tells = []
    if rng.random() < 0.35:
        while d.pay_date.weekday() < 5:
            d.pay_date += timedelta(days=1)
        tells.append("weekend_pay_date")
    if rng.random() < 0.25:
        prof.ein = people.ein(rng, valid=False)
        tells.append("invalid_ein")
    if rng.random() < 0.25:
        d.period_end = d.period_end + timedelta(days=rng.choice([-3, 2, 4]))
        tells.append("period_length")
    tpl = rng.choice(TEMPLATES)
    pdf, _ = render(d, tpl)
    prod, cre = spoofable(rng, tpl, AI_TOOL_PRODUCERS + BROWSER, p_spoof=0.5)
    when = datetime.combine(d.pay_date, datetime.min.time()) + timedelta(days=rng.randint(1, 200))
    pdf = set_meta(pdf, prod, cre, when)
    return pdf, {
        "label": 1,
        "kind": "regen_careful",
        "template": tpl,
        "tells": "|".join(tells) or "none",
        "direction": direction,
        "truth": real_truth,
    }


FORGERIES = {
    "overlay_net": forge_overlay_net,
    "overlay_consistent": forge_overlay_consistent,
    "clean_edit": forge_clean_edit,
    "regen_naive": forge_regen_naive,
    "regen_careful": forge_regen_careful,
}