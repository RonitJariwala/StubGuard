"""The field reader on layouts it was never tuned for."""

import random
from datetime import date

import pytest

from stubguard.crosscheck import same_person
from stubguard.extract import classify_label, parse_date, parse_number, parse_words, words_from_pdf
from synth.forge import _sim_in_range
from synth.payroll import random_profile
from synth.render import render

MAX = date(2026, 12, 16)


@pytest.mark.parametrize(
    "text,value",
    [
        ("1,234.56", 1234.56),
        ("$1,234.56", 1234.56),
        ("1,234.56-", -1234.56),
        ("(12.00)", -12.0),
        ("-5.25", -5.25),
        ("12-3456789", None),
        ("03/01/2026", None),
        ("$", None),
        ("2,1", None),
    ],
)
def test_amounts(text, value):
    assert parse_number(text) == value


@pytest.mark.parametrize(
    "text", ["04/10/2026", "4/10/26", "2026-04-10", "Apr 10, 2026", "April 10, 2026", "10-Apr-2026"]
)
def test_dates(text):
    assert parse_date(text) == date(2026, 4, 10)


def test_september_is_not_mangled():
    assert parse_date("September 4, 2026") == parse_date("Sept 4, 2026") == date(2026, 9, 4)


@pytest.mark.parametrize(
    "label,key",
    [
        ("Federal W/H", "fit"),
        ("Fed Income Tax", "fit"),
        ("FICA - Soc Sec", "ss"),
        ("OASDI", "ss"),
        ("FICA - Medicare", "medicare"),
        ("Medicare Tax", "medicare"),
        ("GA State Tax", "sit"),
        ("MI State W/H", "sit"),
        ("CA SDI", None),
        ("401(k) Pre-Tax", "k401"),
        ("Medical Ins", "health"),
        ("Net Check", "net"),
        ("Take Home Pay", "net"),
        ("Total Withholdings", "total_deductions"),
        ("Gross Earnings", "gross"),
        ("REG", "earning"),
        ("Federal ID", None),
    ],
)
def test_labels(label, key):
    assert classify_label(label) == key


def test_names_in_either_order():
    assert same_person("Doe, Jane Q.", "Jane Doe") and not same_person("Doe, Jane", "Jane Smith")


@pytest.mark.parametrize("layout", ["D", "E"])
@pytest.mark.parametrize("seed", range(4))
def test_unfamiliar_layouts_read_correctly(tmp_path, layout, seed):
    rng = random.Random(seed)
    d = _sim_in_range(random_profile(rng), 2026, rng, MAX)
    pdf, _ = render(d, layout)
    p = tmp_path / "s.pdf"
    p.write_bytes(pdf)
    s = parse_words(words_from_pdf(p))
    assert s.gross.current == pytest.approx(d.gross.current) and s.gross.ytd == pytest.approx(d.gross.ytd)
    assert s.net.current == pytest.approx(d.net.current) and s.net.ytd == pytest.approx(d.net.ytd)
    assert s.total_deductions.current == pytest.approx(d.total_ded.current)
    assert {k: v.current for k, v in s.deductions.items()} == pytest.approx({x.key: x.current for x in d.deductions})
    assert (s.pay_date, s.period_start, s.period_end) == (d.pay_date, d.period_start, d.period_end)
    assert s.ein == d.profile.ein and s.employee_id == d.profile.employee_id
    assert same_person(s.employee, d.profile.employee)
    for got, want in zip(s.earnings, d.earnings, strict=False):
        if want.rate and want.current:
            assert (got.rate, got.hours) == (pytest.approx(want.rate), pytest.approx(want.hours))