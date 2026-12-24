"""Two extra pay stub layouts that mimic real-world variety. Held out from training.

D: side-by-side earnings and deduction tables, a summary band with labels above values,
   "This Period / Year to Date" columns and dollar signs.
E: an older system: trailing-minus deductions, month-name dates, two-digit years,
   "Last, First" names, hours before rate, abbreviated labels.
"""

from __future__ import annotations

from reportlab.lib.pagesizes import letter

from .payroll import StubData
from .render import Page, money

W, H = letter
EARN = {
    "D": {"regular": "Regular Earnings", "overtime": "Overtime", "salary": "Salary", "bonus": "Bonus"},
    "E": {"regular": "REG", "overtime": "OT", "salary": "SAL", "bonus": "BONUS"},
}
DED = {
    "D": {
        "fit": "Fed Income Tax",
        "ss": "Social Security Tax",
        "medicare": "Medicare Tax",
        "sit": "{st} State Tax",
        "k401": "401(k) Pre-Tax",
        "health": "Medical Pre-Tax",
    },
    "E": {
        "fit": "Federal W/H",
        "ss": "FICA - Soc Sec",
        "medicare": "FICA - Medicare",
        "sit": "{st} State W/H",
        "k401": "401K Deferral",
        "health": "Medical Ins",
    },
}
FREQ = {
    "D": {"weekly": "Weekly", "biweekly": "Bi-weekly", "semimonthly": "Semi-monthly", "monthly": "Monthly"},
    "E": {"weekly": "Weekly", "biweekly": "Bi-Weekly", "semimonthly": "Semi-Monthly", "monthly": "Monthly"},
}


def dollars(v: float) -> str:
    return f"${v:,.2f}"


def minus(v: float) -> str:
    return f"{v:,.2f}-"


def render_d(d: StubData, overrides: dict | None = None):
    pg = Page(overrides)
    c = pg.c
    p = d.profile
    f, fb = "Helvetica", "Helvetica-Bold"
    pg.text(40, 752, p.employer, fb, 14)
    pg.text(40, 739, p.employer_addr, f, 8)
    pg.text(40, 728, f"FEIN: {p.ein}", f, 8)
    pg.text(572, 752, "Statement of Earnings", fb, 11, "right")
    pg.text(572, 739, f"Advice Date: {d.pay_date:%b %d, %Y}", f, 8, "right")
    pg.text(572, 728, f"Period: {d.period_start:%m/%d/%Y} - {d.period_end:%m/%d/%Y}", f, 8, "right")
    pg.text(572, 717, f"Pay Frequency: {FREQ['D'][p.frequency]}", f, 8, "right")
    c.setLineWidth(0.6)
    c.line(40, 706, 572, 706)
    pg.text(40, 690, f"Name: {p.employee}", fb, 9)
    pg.text(40, 678, f"Employee #: {p.employee_id}", f, 8)
    pg.text(200, 678, f"Tax State: {p.state}", f, 8)

    y = 648
    hdr = [
        (40, "Earnings", "left"),
        (178, "Rate", "right"),
        (218, "Hours", "right"),
        (268, "This Period", "right"),
        (318, "Year to Date", "right"),
        (338, "Deductions", "left"),
        (480, "This Period", "right"),
        (572, "Year to Date", "right"),
    ]
    for x, t, a in hdr:
        pg.text(x, y, t, fb, 8, a)
    c.line(40, y - 4, 318, y - 4)
    c.line(338, y - 4, 572, y - 4)
    st = p.state
    rows = max(len(d.earnings), len(d.deductions))
    for i in range(rows):
        y -= 12
        if i < len(d.earnings):
            e = d.earnings[i]
            pg.text(40, y, EARN["D"][e.key], f, 8)
            if e.rate is not None and e.current:
                pg.text(178, y, f"{e.rate:.2f}", f, 8, "right", key=f"earn:{i}:rate")
                pg.text(218, y, f"{e.hours:.2f}", f, 8, "right", key=f"earn:{i}:hours")
            pg.text(268, y, dollars(e.current), f, 8, "right", key=f"earn:{i}:current")
            pg.text(318, y, dollars(e.ytd), f, 8, "right", key=f"earn:{i}:ytd")
        if i < len(d.deductions):
            dl = d.deductions[i]
            pg.text(338, y, DED["D"][dl.key].format(st=st), f, 8)
            pg.text(480, y, dollars(dl.current), f, 8, "right", key=f"ded:{dl.key}:current")
            pg.text(572, y, dollars(dl.ytd), f, 8, "right", key=f"ded:{dl.key}:ytd")

    # summary band: labels above values
    y -= 34
    c.setFillColorRGB(0.94, 0.95, 0.97)
    c.rect(40, y - 26, 532, 44, fill=1, stroke=0)
    for x, label, line, key in (
        (190, "Gross Pay", d.gross, "gross"),
        (380, "Total Deductions", d.total_ded, "total_ded"),
        (565, "Net Pay", d.net, "net"),
    ):
        pg.text(x, y + 4, label, fb, 8, "right")
        pg.text(x, y - 12, dollars(line.current), fb, 11, "right", key=f"{key}:current")
    y -= 44
    pg.text(40, y, "Year-to-date totals", fb, 8)
    pg.text(268, y, f"Gross {dollars(d.gross.ytd)}", f, 8, "right", key="gross:ytd")
    pg.text(420, y, f"Deductions {dollars(d.total_ded.ytd)}", f, 8, "right", key="total_ded:ytd")
    pg.text(572, y, f"Net {dollars(d.net.ytd)}", f, 8, "right", key="net:ytd")
    pg.text(40, 60, "This is not a check. Keep for your records.", f, 7)
    return pg.finish()


def render_e(d: StubData, overrides: dict | None = None):
    pg = Page(overrides)
    p = d.profile
    f, fb = "Times-Roman", "Times-Bold"
    given, _, surname = p.employee.rpartition(" ")
    pg.text(W / 2, 752, p.employer.upper(), fb, 13, "center")
    pg.text(W / 2, 739, p.employer_addr, f, 9, "center")
    pg.text(W / 2, 727, f"Federal ID {p.ein}", f, 9, "center")
    pg.text(40, 700, f"Employee: {surname}, {given}", fb, 10)
    pg.text(40, 687, f"Emp No.: {p.employee_id}", f, 9)
    pg.text(40, 674, f"State: {p.state}", f, 9)
    pg.text(340, 700, f"Check Date: {d.pay_date:%B %d, %Y}", f, 9)
    pg.text(340, 687, f"Pay Period: {d.period_start:%m/%d/%y} - {d.period_end:%m/%d/%y}", f, 9)
    pg.text(340, 674, f"Frequency: {FREQ['E'][p.frequency]}", f, 9)

    y = 640
    for x, t, a in (
        (40, "Description", "left"),
        (260, "Hours", "right"),
        (330, "Rate", "right"),
        (450, "Current", "right"),
        (560, "YTD", "right"),
    ):
        pg.text(x, y, t, fb, 9.5, a)
    y -= 15
    for i, e in enumerate(d.earnings):
        pg.text(40, y, EARN["E"][e.key], f, 9.5)
        if e.rate is not None and e.current:
            pg.text(260, y, f"{e.hours:.2f}", f, 9.5, "right", key=f"earn:{i}:hours")
            pg.text(330, y, f"{e.rate:.2f}", f, 9.5, "right", key=f"earn:{i}:rate")
        pg.text(450, y, money(e.current), f, 9.5, "right", key=f"earn:{i}:current")
        pg.text(560, y, money(e.ytd), f, 9.5, "right", key=f"earn:{i}:ytd")
        y -= 13
    pg.text(40, y, "Gross Earnings", fb, 9.5)
    pg.text(450, y, money(d.gross.current), fb, 9.5, "right", key="gross:current")
    pg.text(560, y, money(d.gross.ytd), fb, 9.5, "right", key="gross:ytd")
    y -= 22
    for dl in d.deductions:
        pg.text(40, y, DED["E"][dl.key].format(st=p.state), f, 9.5)
        pg.text(450, y, minus(dl.current), f, 9.5, "right", key=f"ded:{dl.key}:current")
        pg.text(560, y, minus(dl.ytd), f, 9.5, "right", key=f"ded:{dl.key}:ytd")
        y -= 13
    pg.text(40, y, "Total Withholdings", fb, 9.5)
    pg.text(450, y, minus(d.total_ded.current), fb, 9.5, "right", key="total_ded:current")
    pg.text(560, y, minus(d.total_ded.ytd), fb, 9.5, "right", key="total_ded:ytd")
    y -= 24
    pg.text(40, y, "Net Check", fb, 11)
    pg.text(450, y, money(d.net.current), fb, 11, "right", key="net:current")
    pg.text(560, y, money(d.net.ytd), fb, 11, "right", key="net:ytd")
    pg.text(40, 60, "VOID - NON-NEGOTIABLE", f, 8)
    return pg.finish()


RENDERERS = {"D": render_d, "E": render_e}