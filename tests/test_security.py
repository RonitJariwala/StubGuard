"""The server's protections against bad or hostile uploads."""

import io

import pytest
from fastapi.testclient import TestClient

import app

client = TestClient(app.app)


def upload(name, data, **form):
    return client.post("/api/analyze", files={"file": (name, data)}, data=form)


def test_security_headers():
    h = client.get("/api/health").headers
    assert "script-src 'self'" in h["content-security-policy"]
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"


@pytest.mark.parametrize(
    "name,data",
    [
        ("stub.pdf", b"MZ\x90\x00 this is really a program"),
        ("photo.png", b"%PDF-1.7 not a png"),
        ("photo.jpg", b"\x89PNG\r\n\x1a\n not a jpeg"),
    ],
)
def test_contents_must_match_the_extension(name, data):
    r = upload(name, data)
    assert r.status_code == 415 and "isn't really" in r.json()["detail"]


def test_empty_and_unsupported_files():
    assert upload("stub.pdf", b"").status_code == 400
    assert upload("notes.txt", b"hello").status_code == 415


def test_size_limit(monkeypatch):
    monkeypatch.setattr(app, "MAX_BYTES", 1000)
    r = upload("big.pdf", b"%PDF-1.7\n" + b"0" * 5000)
    assert r.status_code == 413


def test_corrupt_pdf_gets_a_clear_error():
    r = upload("broken.pdf", b"%PDF-1.7\n this is not a real pdf body")
    assert r.status_code == 422 and "Couldn't read this file" in r.json()["detail"]


def test_huge_image_is_refused():
    from PIL import Image

    buf = io.BytesIO()
    Image.new("1", (9000, 9000)).save(buf, format="PNG")  # 81 million pixels, a few KB compressed
    r = upload("bomb.png", buf.getvalue())
    assert r.status_code == 422 and "too large" in r.json()["detail"]


def test_slow_files_are_stopped(monkeypatch):
    monkeypatch.setattr(app, "TIMEOUT", 0.001)
    r = client.post("/api/analyze", data={"sample": "genuine_payroll_export.pdf"})
    assert r.status_code == 504
    monkeypatch.undo()
    assert client.post("/api/analyze", data={"sample": "genuine_payroll_export.pdf"}).status_code == 200


def test_rate_limit(monkeypatch):
    monkeypatch.setattr(app, "RATE", 2)
    app._hits.clear()
    codes = [client.post("/api/analyze", data={"sample": "case_pay_stub.pdf"}).status_code for _ in range(3)]
    app._hits.clear()
    assert codes == [200, 200, 429]


def test_images_are_served_separately():
    r = client.post("/api/analyze", data={"sample": "forged_edited_in_pdf_editor.pdf"}).json()
    assert r["page"]["image"] == f"/api/documents/{r['id']}/page.png"
    img = client.get(r["page"]["image"])
    assert img.status_code == 200 and img.content.startswith(b"\x89PNG")
    assert client.get(r["original"]["image"]).status_code == 200
    assert client.get("/api/documents/../../app.py/page.png").status_code == 404
    assert client.get("/api/documents/" + "0" * 64 + "/page.png").status_code == 404


def test_results_survive_a_restart(tmp_path):
    store = app.Store(tmp_path, max_items=5)
    store.put("a" * 64, {"name": "x"}, b"png", None)
    assert app.Store(tmp_path, max_items=5).record("a" * 64) == {"name": "x"}


def test_cache_is_bounded(tmp_path):
    store = app.Store(tmp_path, max_items=3)
    for i in range(6):
        store.put(f"{i:064d}", {"i": i}, b"png", None)
    assert len(list(tmp_path.iterdir())) == 3