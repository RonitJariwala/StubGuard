import random
from datetime import date

import pytest

from stubguard import feedback
from stubguard.analyze import analyze_file
from stubguard.crosscheck import paychecks_vs_deposits, same_person
from stubguard.features import feature_names
from stubguard.verify import Registry
from synth import bank
from synth.forge import FORGERIES, make_genuine

MAX = date(2026, 12, 16)


def write(tmp_path, name, pdf):
    p = tmp_path / name
    p.write_bytes(pdf)
    return p


@pytest.mark.parametrize("kind", ["overlay_net", "overlay_consistent", "clean_edit"])
@pytest.mark.parametrize("seed", range(4))
def test_lowered_income_is_flagged(tmp_path, kind, seed):
    rng = random.Random(seed)
    for _ in range(40):
        pdf, meta = FORGERIES[kind](rng, 2026, MAX)
        if meta["direction"] == "down":
            break
    r = analyze_file(write(tmp_path, "f.pdf", pdf), use_ml=False)
    assert r.risk_band in ("review", "high"), (meta, r.risk_score)


def test_verification_match_and_mismatch(tmp_path):
    rng = random.Random(2)
    pdf, meta = make_genuine(rng, 2026, MAX)
    for _ in range(40):
        fake, fmeta = FORGERIES["regen_careful"](rng, 2026, MAX)
        if fmeta["tells"] == "none":
            break
    reg = Registry.from_truths([meta["truth"], fmeta["truth"]])
    good = analyze_file(write(tmp_path, "g.pdf", pdf), use_ml=False, registry=reg)
    bad = analyze_file(write(tmp_path, "b.pdf", fake), use_ml=False, registry=reg)
    assert good.metrics["verification"] == "pass" and good.risk_band == "low"
    assert bad.metrics["verification"] == "fail" and bad.risk_band == "high"


def test_uncovered_employer_is_skipped(tmp_path):
    pdf, _ = make_genuine(random.Random(4), 2026, MAX)
    r = analyze_file(write(tmp_path, "g.pdf", pdf), use_ml=False, registry=Registry({}))
    assert r.metrics["verification"] == "skip"


@pytest.mark.parametrize("seed", range(5))
def test_bank_genuine_low_and_overlay_high(tmp_path, seed):
    rng = random.Random(seed)
    g, _ = bank.make_genuine(rng, 2026, 5)
    f, _ = bank.forge_deposit_overlay(rng, 2026, 6)
    rg = analyze_file(write(tmp_path, "g.pdf", g))
    rf = analyze_file(write(tmp_path, "f.pdf", f))
    assert rg.metrics["doc_type"] == "bank_statement" and rg.risk_band == "low"
    assert rf.risk_band == "high"
    assert any(x.check_id == "bank.running_balance" and x.status == "fail" for x in rf.findings)


def test_bank_parser_reads_everything(tmp_path):
    st = bank.simulate(random.Random(9), 2026, 3)
    pdf, _ = bank.render(st)
    r = analyze_file(write(tmp_path, "s.pdf", pdf))
    parsed = r.stub
    assert parsed.holder == st.holder
    assert len(parsed.txns) == len(st.txns)
    assert abs(parsed.closing - st.closing) < 0.01


def test_crosscheck_finds_missing_deposit():
    from stubguard.bank import BankStatement, Txn
    from stubguard.models import LineItem, PayStub

    stub = PayStub(employee="Ana R. Diaz", pay_date=date(2026, 4, 10), net=LineItem("Net", 1500.00))
    ok = BankStatement(
        holder="Ana Diaz",
        period_start=date(2026, 4, 1),
        period_end=date(2026, 4, 30),
        txns=[Txn(date(2026, 4, 10), "DIRECT DEP", None, 1500.00, 2000.0)],
    )
    missing = BankStatement(
        holder="Ana Diaz",
        period_start=date(2026, 4, 1),
        period_end=date(2026, 4, 30),
        txns=[Txn(date(2026, 4, 3), "RENT", 900.0, None, 100.0)],
    )
    other = BankStatement(holder="Sam Lee", period_start=date(2026, 4, 1), period_end=date(2026, 4, 30))
    res = paychecks_vs_deposits([("stub", stub)], [("ok", ok), ("missing", missing), ("other", other)])
    assert [(r["statement"], r["status"]) for r in res] == [("ok", "pass"), ("missing", "fail")]
    assert same_person("JASMINE A. JONES", "Jasmine Jones") and not same_person("Ana Diaz", "Ana Lopez")


def test_feedback_roundtrip(tmp_path):
    path = tmp_path / "decisions.csv"
    feats = dict.fromkeys(feature_names(), 0.0)
    feedback.save(feats, 1, "abc", 80, path)
    feedback.save(feats, 0, "abc", 80, path)  # reviewer changed their mind
    feedback.save(feats, 1, "def", 95, path)
    df = feedback.load(path)
    assert len(df) == 2
    assert int(df.loc[df.file_hash == "abc", "label"].iloc[0]) == 0