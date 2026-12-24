import copy
import random
from datetime import date

from stubguard.crosscheck import consecutive_stubs, run_all
from stubguard.models import LineItem, PayStub
from synth.payroll import random_profile, simulate


def stub_from(d, name=None):
    return PayStub(
        employee=name or d.profile.employee,
        ein=d.profile.ein,
        pay_frequency=d.profile.frequency,
        pay_date=d.pay_date,
        gross=LineItem("Gross", d.gross.current, d.gross.ytd),
        net=LineItem("Net", d.net.current, d.net.ytd),
    )


def pair(seed, k=6):
    rng = random.Random(seed)
    prof = random_profile(rng)
    prof.hire_period = 1
    state = rng.getstate()
    a = simulate(copy.deepcopy(prof), 2026, k, rng)
    rng.setstate(state)
    b = simulate(copy.deepcopy(prof), 2026, k + 1, rng)
    return a, b


def test_genuine_consecutive_stubs_agree():
    for seed in range(20):
        a, b = pair(seed)
        res = consecutive_stubs([("a", stub_from(a)), ("b", stub_from(b))])
        assert [r["status"] for r in res] == ["pass"], seed


def test_raised_pay_with_old_ytd_is_caught():
    a, b = pair(3)
    forged = stub_from(b)
    forged.gross = LineItem("Gross", round(b.gross.current * 1.6, 2), b.gross.ytd)
    res = consecutive_stubs([("a", stub_from(a)), ("b", forged)])
    assert res[0]["status"] == "fail" and res[0]["involved"] == ["a", "b"]


def test_ytd_patched_by_the_delta_is_consistent():
    """Documented limit: adjusting YTD by exactly this period's change can't be caught this way."""
    a, b = pair(4)
    forged = stub_from(b)
    delta = round(b.gross.current * 0.4, 2)
    forged.gross = LineItem("Gross", b.gross.current - delta, round(b.gross.ytd - delta, 2))
    forged.net = LineItem("Net", b.net.current - delta, round(b.net.ytd - delta, 2))
    assert consecutive_stubs([("a", stub_from(a)), ("b", forged)])[0]["status"] == "pass"


def test_gap_between_stubs_only_checks_ytd_did_not_shrink():
    a, _ = pair(5, k=4)
    _, c = pair(5, k=7)  # two paychecks missing in between
    assert consecutive_stubs([("a", stub_from(a)), ("c", stub_from(c))]) == []


def test_duplicate_paycheck_with_different_amounts():
    a, _ = pair(6)
    other = stub_from(a)
    other.net = LineItem("Net", a.net.current + 300, a.net.ytd + 300)
    res = consecutive_stubs([("x", stub_from(a)), ("y", other)])
    assert res[0]["check"] == "duplicate_paycheck" and res[0]["status"] == "fail"


def test_other_people_and_years_are_ignored():
    a, b = pair(7)
    assert consecutive_stubs([("a", stub_from(a)), ("b", stub_from(b, "Someone Else"))]) == []
    s1 = PayStub(employee="Ana Diaz", pay_date=date(2025, 12, 26), gross=LineItem("G", 1000, 52000))
    s2 = PayStub(employee="Ana Diaz", pay_date=date(2026, 1, 9), gross=LineItem("G", 1000, 1000))
    assert run_all([("s1", s1), ("s2", s2)], []) == []


def test_api_blames_the_unconfirmed_document():
    from fastapi.testclient import TestClient

    import app

    client = TestClient(app.app)
    names = ["case_pay_stub.pdf", "case_bank_statement_deposit_removed.pdf"]
    for use_registry, severity, blamed in (("true", "high", names[1:]), ("false", "review", names)):
        ids = [
            client.post("/api/analyze", data={"sample": n, "use_registry": use_registry}).json()["id"] for n in names
        ]
        fail = [r for r in client.post("/api/crosscheck", json={"ids": ids}).json() if r["status"] == "fail"]
        assert fail[0]["severity"] == severity and fail[0]["documents"] == blamed
    ids = [
        client.post("/api/analyze", data={"sample": n}).json()["id"]
        for n in ("pair_earlier_pay_stub.pdf", "pair_later_pay_stub_raised.pdf")
    ]
    res = client.post("/api/crosscheck", json={"ids": ids}).json()
    assert res[0]["check"] == "ytd_chain" and res[0]["status"] == "fail"