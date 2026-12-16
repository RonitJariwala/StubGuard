"""Render StubData into PDFs using three different (fictional) payroll layouts.

Every amount's position/font is recorded so forge.py can simulate realistic
'cover and retype' edits at exactly the right spot.
"""
from __future__ import annotations

import io
from dataclasses import dataclass

from reportlab.lib.pagesizes import letter
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

from .payroll import StubData

W, H = letter


@dataclass
class Pos:
    x: float          # right edge for right-aligned text, left edge otherwise
    y: float          # baseline (PDF coordinates, origin bottom-left)
    font: str
    size: float
    text: str
    align: str = "right"


class Page:
    def __init__(self, overrides: dict | None = None):
        self.buf = io.BytesIO()
        self.c = canvas.Canvas(self.buf, pagesize=letter, pageCompression=1)
        self.pos: dict[str, Pos] = {}
        # key -> (font or None, dx, dsize): how an editor re-typeset an edited value
        self.overrides = overrides or {}

    def text(self, x, y, s, font, size, align="left", key=None):
        c = self.c
        if key in self.overrides:
            f, dx, ds = self.overrides[key]
            font, x, size = f or font, x + dx, size + ds
        c.setFont(font, size)
        c.setFillColorRGB(0, 0, 0)
        {"left": c.drawString, "right": c.drawRightString, "center": c.drawCentredString}[align](x, y, s)
        if key:
            self.pos[key] = Pos(x, y, font, size, s, align)

    def finish(self) -> tuple[bytes, dict[str, Pos]]:
        self.c.showPage()
        self.c.save()
        return self.buf.getvalue(), self.pos


def money(v: float) -> str:
    return f"{v:,.2f}"


FREQ_LABEL = {
    "A": {"weekly": "Weekly", "biweekly": "Biweekly", "semimonthly": "Semi-Monthly", "monthly": "Monthly"},
    "B": {"weekly": "Weekly", "biweekly": "Bi-Weekly", "semimonthly": "Semi-Monthly", "monthly": "Monthly"},
    "C": {"weekly": "WEEKLY", "biweekly": "BIWEEKLY", "semimonthly": "SEMIMONTHLY", "monthly": "MONTHLY"},
}
EARN_LABEL = {
    "A": {"regular": "Regular", "overtime": "Overtime", "salary": "Salary", "bonus": "Bonus"},
    "B": {"regular": "Regular Pay", "overtime": "Overtime Pay", "salary": "Salary", "bonus": "Bonus"},
    "C": {"regular": "REGULAR", "overtime": "OVERTIME", "salary": "SALARY", "bonus": "BONUS"},
}
DED_LABEL = {
    "A": {"fit": "Federal Income Tax", "ss": "Social Security", "medicare": "Medicare",
          "sit": "State Income Tax", "k401": "401(k)", "health": "Health Insurance"},
    "B": {"fit": "Fed Withholding", "ss": "OASDI", "medicare": "Medicare", "sit": "State Tax",
          "k401": "401(k)", "health": "Medical"},
    "C": {"fit": "FIT", "ss": "FICA-SS", "medicare": "FICA-MED", "sit": "SIT", "k401": "401K",
          "health": "HEALTH INS"},
}
SUMMARY_LABEL = {
    "A": ("Gross Pay", "Total Deductions", "Net Pay"),
    "B": ("Gross Earnings", "Total Deductions", "Take Home Pay"),
    "C": ("TOTAL GROSS", "TOTAL DEDUCTIONS", "NET PAY"),
}
FONTS = {"A": ("Helvetica", "Helvetica-Bold"), "B": ("Times-Roman", "Times-Bold"),
         "C": ("Courier", "Courier-Bold")}
# x positions of right-aligned columns: rate, hours, current, ytd
COLS = {"A": (300, 370, 470, 572), "B": (250, 320, 430, 540), "C": (330, 390, 480, 570)}


def render(d: StubData, tpl: str, overrides: dict | None = None) -> tuple[bytes, dict[str, Pos]]:
    pg = Page(overrides)
    c = pg.c
    reg, bold = FONTS[tpl]
    rx, hx, cx, yx = COLS[tpl]
    p = d.profile
    up = (lambda s: s.upper()) if tpl == "C" else (lambda s: s)
    fmt = lambda dt: dt.strftime("%m/%d/%Y")

    # ---- header
    if tpl == "A":
        c.setFillColorRGB(0.92, 0.94, 0.97)
        c.rect(30, 700, W - 60, 66, fill=1, stroke=0)
        pg.text(40, 748, p.employer, bold, 14)
        pg.text(40, 734, p.employer_addr, reg, 8.5)
        pg.text(40, 722, f"EIN: {p.ein}", reg, 8.5)
        pg.text(572, 748, "Earnings Statement", bold, 13, "right")
        pg.text(572, 734, f"Pay Date: {fmt(d.pay_date)}", reg, 8.5, "right")
        pg.text(572, 722, f"Pay Period: {fmt(d.period_start)} - {fmt(d.period_end)}", reg, 8.5, "right")
        pg.text(572, 710, f"Pay Frequency: {FREQ_LABEL[tpl][p.frequency]}", reg, 8.5, "right")
        y = 680
        pg.text(40, y, f"Employee: {p.employee}", bold, 9.5)
        pg.text(330, y, f"Work State: {p.state}", reg, 9)
        pg.text(40, y - 12, f"Employee ID: {p.employee_id}", reg, 9)
        pg.text(40, y - 24, f"SSN: XXX-XX-{p.ssn_last4}", reg, 9)
        pg.text(40, y - 36, f"Address: {p.address}", reg, 9)
        y = 610
    elif tpl == "B":
        pg.text(W / 2, 750, p.employer, bold, 15, "center")
        pg.text(W / 2, 736, p.employer_addr, reg, 9, "center")
        pg.text(W / 2, 724, f"Federal EIN: {p.ein}", reg, 9, "center")
        c.setLineWidth(0.8)
        c.line(40, 714, W - 40, 714)
        pg.text(40, 696, f"Employee: {p.employee}", bold, 10)
        pg.text(360, 696, f"Check Date: {fmt(d.pay_date)}", reg, 10)
        pg.text(40, 682, f"Employee ID: {p.employee_id}", reg, 10)
        pg.text(360, 682, f"Period Beginning: {fmt(d.period_start)}", reg, 10)
        pg.text(40, 668, f"State: {p.state}", reg, 10)
        pg.text(360, 668, f"Period Ending: {fmt(d.period_end)}", reg, 10)
        pg.text(40, 654, f"Pay Schedule: {FREQ_LABEL[tpl][p.frequency]}", reg, 10)
        y = 620
    else:
        pg.text(40, 750, up(p.employer), bold, 11)
        pg.text(40, 738, up(p.employer_addr), reg, 8.5)
        pg.text(40, 726, f"EIN {p.ein}", reg, 8.5)
        pg.text(400, 750, f"CHECK DATE: {fmt(d.pay_date)}", reg, 8.5)
        pg.text(400, 738, f"FREQ: {FREQ_LABEL[tpl][p.frequency]}", reg, 8.5)
        pg.text(40, 700, f"EMPLOYEE: {up(p.employee)}", bold, 9)
        pg.text(40, 688, f"ID: {p.employee_id}   SSN: XXX-XX-{p.ssn_last4}", reg, 8.5)
        pg.text(40, 676, f"PERIOD: {fmt(d.period_start)} TO {fmt(d.period_end)}", reg, 8.5)
        pg.text(400, 700, f"WORK STATE: {p.state}", reg, 8.5)
        c.setDash(2, 2)
        c.line(40, 664, W - 40, 664)
        c.setDash()
        y = 640

    size = {"A": 9, "B": 10, "C": 8.5}[tpl]
    step = size + 4.5

    # ---- earnings
    pg.text(40, y, up("Earnings"), bold, size)
    for x, lab in ((rx, "Rate"), (hx, "Hours"), (cx, "Current"), (yx, "YTD")):
        pg.text(x, y, up(lab), bold, size, "right")
    y -= step
    for i, e in enumerate(d.earnings):
        pg.text(40, y, EARN_LABEL[tpl][e.key], reg, size)
        if e.rate is not None and e.current:
            pg.text(rx, y, f"{e.rate:.2f}", reg, size, "right", key=f"earn:{i}:rate")
            pg.text(hx, y, f"{e.hours:.2f}", reg, size, "right", key=f"earn:{i}:hours")
        pg.text(cx, y, money(e.current), reg, size, "right", key=f"earn:{i}:current")
        pg.text(yx, y, money(e.ytd), reg, size, "right", key=f"earn:{i}:ytd")
        y -= step
    c.setLineWidth(0.5)
    c.line(cx - 70, y + step - 4, yx, y + step - 4)
    g_lab, t_lab, n_lab = SUMMARY_LABEL[tpl]
    pg.text(40, y, g_lab, bold, size)
    pg.text(cx, y, money(d.gross.current), bold, size, "right", key="gross:current")
    pg.text(yx, y, money(d.gross.ytd), bold, size, "right", key="gross:ytd")
    y -= step * 2

    # ---- deductions
    pg.text(40, y, up("Deductions"), bold, size)
    pg.text(cx, y, up("Current"), bold, size, "right")
    pg.text(yx, y, up("YTD"), bold, size, "right")
    y -= step
    for dl in d.deductions:
        pg.text(40, y, DED_LABEL[tpl][dl.key], reg, size)
        pg.text(cx, y, money(dl.current), reg, size, "right", key=f"ded:{dl.key}:current")
        pg.text(yx, y, money(dl.ytd), reg, size, "right", key=f"ded:{dl.key}:ytd")
        y -= step
    c.line(cx - 70, y + step - 4, yx, y + step - 4)
    pg.text(40, y, t_lab, bold, size)
    pg.text(cx, y, money(d.total_ded.current), bold, size, "right", key="total_ded:current")
    pg.text(yx, y, money(d.total_ded.ytd), bold, size, "right", key="total_ded:ytd")
    y -= step * 2

    # ---- net
    nsize = size + 2
    if tpl == "A":
        c.setFillColorRGB(0.92, 0.94, 0.97)
        c.rect(30, y - 6, W - 60, nsize + 12, fill=1, stroke=0)
    pg.text(40, y, n_lab, bold, nsize)
    pg.text(cx, y, money(d.net.current), bold, nsize, "right", key="net:current")
    pg.text(yx, y, money(d.net.ytd), bold, nsize, "right", key="net:ytd")

    foot = {"A": "This statement is for your records. Direct payroll questions to your employer.",
            "B": "Retain this statement for your records.",
            "C": "*** NON-NEGOTIABLE *** KEEP FOR YOUR RECORDS"}[tpl]
    pg.text(40, 60, foot, reg, 7.5)
    return pg.finish()


def text_width(s: str, font: str, size: float) -> float:
    return stringWidth(s, font, size)
