from datetime import date

import pytest

from stubguard.models import LineItem, PayStub
from stubguard.rules import run_rules


def stub(**over) -> PayStub:
    """A correct biweekly stub: $2,000 gross, Texas, 6th pay period."""
    s = PayStub(
        ein="12-3456789",
        work_state="TX",
        pay_frequency="biweekly",
        period_start=date(2026, 3, 2),
        period_end=date(2026, 3, 15),
        pay_date=date(2026, 3, 20),
        earnings=[LineItem("Regular", 2000.00, 12000.00, rate=25.00, hours=80.0)],
        deductions={
            "fit": LineItem("Federal Income Tax", 180.00, 1080.00),
            "ss": LineItem("Social Security", 124.00, 744.00),
            "medicare": LineItem("Medicare", 29.00, 174.00),
        },
        gross=LineItem("Gross Pay", 2000.00, 12000.00),
        total_deductions=LineItem("Total Deductions", 333.00, 1998.00),
        net=LineItem("Net Pay", 1667.00, 10002.00),
    )
    for k, v in over.items():
        setattr(s, k, v)
    return s


def status(s: PayStub) -> dict[str, str]:
    return {f.check_id: f.status for f in run_rules(s)}


def test_clean_stub_passes_everything():
    st = status(stub())
    assert "fail" not in st.values(), st


def test_inflated_net_pay_fails_net_equation():
    s = stub(net=LineItem("Net Pay", 2667.00, 10002.00))
    st = status(s)
    assert st["math.net_equation"] == "fail"
    assert st["ytd.not_below_current"] == "pass"


def test_inflated_gross_with_untouched_taxes_fails_fica():
    s = stub(
        earnings=[LineItem("Regular", 3500.00, 13500.00, rate=25.0, hours=140.0)],
        gross=LineItem("Gross Pay", 3500.00, 13500.00),
        net=LineItem("Net Pay", 3167.00, 11502.00),
        total_deductions=LineItem("Total Deductions", 333.00, 1998.00),
    )
    st = status(s)
    assert st["math.net_equation"] == "pass"  # forger kept the equation balanced
    assert st["statutory.social_security_rate"] == "fail"
    assert st["statutory.medicare_rate"] == "fail"


def test_state_tax_in_texas_fails():
    s = stub()
    s.deductions["sit"] = LineItem("State Income Tax", 80.00, 480.00)
    s.total_deductions = LineItem("Total Deductions", 413.00, 2478.00)
    s.net = LineItem("Net Pay", 1587.00, 9522.00)
    assert status(s)["statutory.state_tax"] == "fail"


def test_ytd_too_many_periods_fails():
    s = stub(
        earnings=[LineItem("Regular", 2000.00, 40000.00, rate=25.0, hours=80.0)],
        gross=LineItem("Gross Pay", 2000.00, 40000.00),
    )
    assert status(s)["ytd.periods_consistency"] == "fail"


def test_bonus_does_not_trip_ytd_rule():
    """Bonus inflates YTD gross; the rule should use the salary line."""
    s = stub(
        earnings=[LineItem("Salary", 2000.00, 12000.00), LineItem("Bonus", 0.00, 9000.00)],
        gross=LineItem("Gross Pay", 2000.00, 21000.00),
        net=LineItem("Net Pay", 1667.00, 19002.00),
    )
    assert status(s)["ytd.periods_consistency"] == "pass"


def test_hours_times_rate():
    s = stub(earnings=[LineItem("Regular", 2400.00, 12000.00, rate=25.0, hours=80.0)])
    assert status(s)["math.hours_x_rate"] == "fail"


def test_ss_over_annual_cap_fails():
    s = stub()
    s.deductions["ss"] = LineItem("Social Security", 124.00, 12000.00)
    assert status(s)["ytd.social_security_cap"] == "fail"


def test_invalid_ein_prefix():
    assert status(stub(ein="07-1234567"))["identity.ein"] == "fail"


@pytest.mark.parametrize(
    "pay_date,expected",
    [
        (date(2026, 3, 21), "warn"),  # Saturday
        (date(2026, 4, 30), "fail"),  # 46 days after period end
    ],
)
def test_pay_date_checks(pay_date, expected):
    assert status(stub(pay_date=pay_date))["dates.pay_period"] == expected


def test_missing_fields_skip_not_fail():
    st = status(PayStub())
    assert set(st.values()) <= {"skip"}