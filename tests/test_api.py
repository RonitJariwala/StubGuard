from pathlib import Path

from fastapi.testclient import TestClient

import app

client = TestClient(app.app)


def test_info_and_samples():
    info = client.get("/api/info").json()
    assert set(info) == {"model", "registry", "ocr"}
    samples = client.get("/api/samples").json()
    assert {s["group"] for s in samples} == {"genuine", "altered", "case"}


def test_analyze_sample_returns_everything_the_ui_needs():
    r = client.post("/api/analyze", data={"sample": "forged_edited_in_pdf_editor.pdf"}).json()
    assert r["risk_band"] == "high"
    assert [x["n"] for x in r["reasons"]] == list(range(1, len(r["reasons"]) + 1))
    assert r["page"]["image"].startswith("/api/documents/") and r["page"]["width"] > 0
    assert r["original"] and r["original"]["changes"]
    assert any(x["boxes"] for x in r["reasons"])


def test_upload_and_settings():
    data = Path("samples/forged_careful_regeneration.pdf").read_bytes()
    files = {"file": ("stub.pdf", data, "application/pdf")}
    with_records = client.post("/api/analyze", files=files, data={"use_registry": "true"}).json()
    without = client.post("/api/analyze", files=files, data={"use_registry": "false"}).json()
    assert with_records["verification"] == "fail" and with_records["risk_band"] == "high"
    assert without["verification"] == "skip"


def test_crosscheck_and_decision(tmp_path, monkeypatch):
    from stubguard import feedback

    monkeypatch.setattr(feedback, "DEFAULT", tmp_path / "decisions.csv")
    monkeypatch.setattr(feedback.save, "__defaults__", (tmp_path / "decisions.csv",))
    ids = [
        client.post("/api/analyze", data={"sample": s}).json()["id"]
        for s in ("case_pay_stub.pdf", "case_bank_statement.pdf", "case_bank_statement_deposit_removed.pdf")
    ]
    res = client.post("/api/crosscheck", json={"ids": ids}).json()
    assert sorted(r["status"] for r in res) == ["fail", "pass"]
    assert client.post("/api/feedback", json={"id": ids[0], "label": "genuine"}).json() == {"saved": True}
    assert (tmp_path / "decisions.csv").exists()


def test_bad_requests():
    assert client.post("/api/analyze", files={"file": ("notes.txt", b"hi")}).status_code == 415
    assert client.post("/api/analyze", data={"sample": "../app.py"}).status_code == 404
    assert client.get("/api/samples/../../app.py").status_code == 404
    assert client.post("/api/feedback", json={"id": "nope", "label": "altered"}).status_code == 404