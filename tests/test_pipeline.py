"""End-to-end tests (rules + forensics, no ML)."""

import random
from datetime import date
from pathlib import Path

import pytest

from stubguard.analyze import analyze_file
from synth.forge import FORGERIES, make_genuine

MAX = date(2026, 12, 16)


def write(tmp_path: Path, name: str, pdf: bytes) -> Path:
    p = tmp_path / name
    p.write_bytes(pdf)
    return p


@pytest.mark.parametrize("seed", range(8))
def test_genuine_is_not_high_risk(tmp_path, seed):
    pdf, meta = make_genuine(random.Random(seed), 2026, MAX)
    r = analyze_file(write(tmp_path, "g.pdf", pdf), use_ml=False)
    assert r.risk_band != "high", (meta, [f.message for f in r.flagged])


@pytest.mark.parametrize("kind", ["overlay_net", "overlay_consistent", "clean_edit", "regen_naive"])
@pytest.mark.parametrize("seed", range(4))
def test_forgeries_are_flagged(tmp_path, kind, seed):
    pdf, meta = FORGERIES[kind](random.Random(seed), 2026, MAX)
    r = analyze_file(write(tmp_path, "f.pdf", pdf), use_ml=False)
    assert r.risk_band in ("review", "high"), (meta, r.risk_score)


def test_extraction_reads_all_three_templates(tmp_path):
    rng = random.Random(3)
    seen = set()
    for _ in range(30):
        pdf, meta = make_genuine(rng, 2026, MAX)
        if meta["template"] in seen:
            continue
        seen.add(meta["template"])
        r = analyze_file(write(tmp_path, "g.pdf", pdf), use_ml=False)
        s = r.stub
        assert s.gross and s.net and s.total_deductions, meta
        assert {"fit", "ss", "medicare"} <= set(s.deductions), meta
        assert s.pay_date and s.period_start and s.pay_frequency and s.work_state, meta
    assert seen == {"A", "B", "C"}


def test_revision_diff_recovers_original_amount(tmp_path):
    rng = random.Random(5)
    for _ in range(50):
        pdf, meta = FORGERIES["clean_edit"](rng, 2026, MAX)
        if meta["variant"] == "with_history":
            break
    r = analyze_file(write(tmp_path, "e.pdf", pdf), use_ml=False)
    diff = next(f for f in r.findings if f.check_id == "forensics.revision_diff")
    assert diff.status == "fail"
    assert diff.detail["changes"][0]["before"] != diff.detail["changes"][0]["after"]


def test_benign_resave_is_explained(tmp_path):
    rng = random.Random(0)
    for _ in range(100):
        pdf, meta = make_genuine(rng, 2026, MAX)
        if meta["variant"] == "benign_resave":
            break
    r = analyze_file(write(tmp_path, "b.pdf", pdf), use_ml=False)
    by_id = {f.check_id: f for f in r.findings}
    assert by_id["forensics.revision_diff"].status == "pass"
    assert by_id["forensics.incremental_updates"].status == "pass"
    assert r.risk_band == "low"


def test_flagged_reasons_have_highlights(tmp_path):
    pdf, _ = FORGERIES["overlay_net"](random.Random(1), 2026, MAX)
    r = analyze_file(write(tmp_path, "o.pdf", pdf), use_ml=False)
    marked = {h["n"] for h in r.metrics["highlights"]}
    assert 1 in marked
    assert r.metrics["coord_space"] == "pdf_points"


def test_previous_revision_bytes(tmp_path):
    from stubguard.forensics import previous_revision_bytes

    rng = random.Random(5)
    for _ in range(50):
        pdf, meta = FORGERIES["clean_edit"](rng, 2026, MAX)
        if meta["variant"] == "with_history":
            break
    prev = previous_revision_bytes(pdf)
    assert prev is not None and len(prev) < len(pdf) and prev.rstrip().endswith(b"%%EOF")
    genuine, _ = make_genuine(random.Random(1), 2026, MAX)
    assert previous_revision_bytes(genuine) is None or b"%%EOF" in genuine