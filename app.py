"""StubGuard web app: JSON API plus the React frontend. Run with: python app.py"""
from __future__ import annotations

import base64
import hashlib
import io
import os
import tempfile
from collections import OrderedDict
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel

from stubguard import feedback
from stubguard.analyze import analyze_file, load_model
from stubguard.crosscheck import run_all
from stubguard.extract import tesseract_available
from stubguard.forensics import previous_revision_bytes

ROOT = Path(__file__).resolve().parent
SAMPLES = ROOT / "samples"
REGISTRY = SAMPLES / "registry.json"
DIST = ROOT / "frontend" / "dist"
MAX_BYTES = 20 * 1024 * 1024
TYPES = {".pdf", ".png", ".jpg", ".jpeg"}

SAMPLE_INFO = {
    "genuine_payroll_export.pdf": ("genuine", "Payroll export", "Straight from the payroll system."),
    "genuine_resaved_by_applicant.pdf": ("genuine", "Re-saved by the applicant", "Saved again in a PDF editor, numbers untouched."),
    "genuine_scan.jpg": ("genuine", "Photo of a pay stub", "Read with OCR."),
    "genuine_bank_statement.pdf": ("genuine", "Bank statement", "Every balance reconciles."),
    "forged_net_pay_covered_and_retyped.pdf": ("altered", "Net pay covered and retyped", "White box over the real number."),
    "forged_income_lowered.pdf": ("altered", "Income lowered", "Pay reduced to qualify, taxes left alone."),
    "forged_pay_inflated_math_balanced.pdf": ("altered", "Pay raised, math balanced", "Net still equals gross minus deductions."),
    "forged_edited_in_pdf_editor.pdf": ("altered", "Edited in a PDF editor", "The original version is still inside the file."),
    "forged_edited_then_printed.pdf": ("altered", "Edited, then printed to PDF", "Edit history erased."),
    "forged_ai_generated.pdf": ("altered", "AI-generated", "Plausible layout, impossible numbers."),
    "forged_careful_regeneration.pdf": ("altered", "Careful regeneration", "Correct math; only employer records catch it."),
    "forged_scan_net_pay_painted.jpg": ("altered", "Photo with net pay painted over", "Edited in an image editor."),
    "forged_bank_deposit_lowered.pdf": ("altered", "Bank deposit lowered", "Balances no longer add up."),
    "case_pay_stub.pdf": ("case", "Jasmine: pay stub", "Paid 10/09/2026."),
    "case_bank_statement.pdf": ("case", "Jasmine: bank statement", "October, includes that paycheck."),
    "case_bank_statement_deposit_removed.pdf": ("case", "Jasmine: statement, deposit removed", "Re-balanced so it looks consistent on its own."),
    "pair_earlier_pay_stub.pdf": ("case", "Marcus: pay stub", "Paid 09/11/2026."),
    "pair_later_pay_stub_raised.pdf": ("case", "Marcus: next pay stub, pay raised", "Taxes fixed, year-to-date left alone. Passes on its own."),
}

app = FastAPI(title="StubGuard", version="2.0")
_cache: OrderedDict[str, dict] = OrderedDict()      # doc id -> parsed result, for cross-checks and decisions


def _remember(doc_id: str, entry: dict) -> None:
    _cache[doc_id] = entry
    _cache.move_to_end(doc_id)
    while len(_cache) > 300:
        _cache.popitem(last=False)


def _png(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def render_page(data: bytes, suffix: str) -> dict:
    """Page image plus its size in the same units as the highlight boxes."""
    if suffix == ".pdf":
        import pypdfium2 as pdfium
        page = pdfium.PdfDocument(data)[0]
        w, h = page.get_size()
        return {"image": _png(page.render(scale=2).to_pil().convert("RGB")), "width": w, "height": h}
    img = Image.open(io.BytesIO(data)).convert("RGB")
    w, h = img.size
    if w > 1600:
        img = img.resize((1600, round(h * 1600 / w)))
    return {"image": _png(img), "width": w, "height": h}


def analyze_bytes(name: str, data: bytes, use_ml: bool, use_registry: bool) -> dict:
    suffix = Path(name).suffix.lower()
    if suffix not in TYPES:
        raise HTTPException(415, "Upload a PDF, PNG or JPG file.")
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Files must be under 20 MB.")
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as fh:
        fh.write(data)
        tmp = fh.name
    try:
        registry = str(REGISTRY) if use_registry and REGISTRY.exists() else None
        r = analyze_file(tmp, use_ml=use_ml, registry=registry)
    except Exception as exc:
        raise HTTPException(422, f"Couldn't read this file ({exc}). Try a PDF exported from the "
                                 "payroll or bank site, or a sharp, well-lit photo.")
    finally:
        os.unlink(tmp)

    m = r.metrics
    marks = m.get("highlights", [])
    reasons = [{"n": n, "check_id": f.check_id, "category": f.category, "status": f.status,
                "message": f.message, "boxes": [h["box"] for h in marks if h["n"] == n]}
               for n, f in enumerate(r.flagged, start=1)]
    original = None
    rev = next((f for f in r.flagged if f.check_id == "forensics.revision_diff"), None)
    prev = previous_revision_bytes(data) if rev and suffix == ".pdf" else None
    if prev:
        original = render_page(prev, ".pdf")
        original["changes"] = [{"before": c["before"], "after": c["after"], "box": c.get("box")}
                               for c in rev.detail.get("changes", [])]

    doc_id = hashlib.sha256(data).hexdigest()
    doc_type = m.get("doc_type", "pay_stub")
    _remember(doc_id, {"name": name, "doc_type": doc_type, "stub": r.stub, "features": m.get("features"),
                       "risk_score": r.risk_score, "verification": m.get("verification")})
    return {
        "id": doc_id, "name": name, "doc_type": doc_type,
        "risk_score": r.risk_score, "risk_band": r.risk_band,
        "ml_probability": r.ml_probability, "verification": m.get("verification"),
        "registry_used": bool(use_registry and REGISTRY.exists()),
        "coverage": m.get("coverage"), "reasons": reasons,
        "checks": [{"check_id": f.check_id, "category": f.category, "status": f.status,
                    "message": f.message} for f in r.findings],
        "extracted": r.stub.to_dict(),
        "page": render_page(data, suffix), "original": original,
        "decision_allowed": doc_type == "pay_stub" and bool(m.get("features")),
    }


def _flag(v: str) -> bool:
    return str(v).lower() in ("1", "true", "yes", "on")


@app.get("/api/info")
def info():
    return {"model": load_model() is not None, "registry": REGISTRY.exists(), "ocr": tesseract_available()}


@app.get("/api/samples")
def samples():
    out = []
    for name, (group, title, desc) in SAMPLE_INFO.items():
        if (SAMPLES / name).exists():
            kind = "Bank statement" if "bank" in name else "Photo" if name.endswith(".jpg") else "Pay stub"
            out.append({"name": name, "group": group, "title": title, "description": desc, "kind": kind})
    return out


@app.get("/api/samples/{name}")
def sample_file(name: str):
    if name not in SAMPLE_INFO or not (SAMPLES / name).exists():
        raise HTTPException(404, "No such sample.")
    return FileResponse(SAMPLES / name)


@app.post("/api/analyze")
def analyze(file: UploadFile | None = File(None), sample: str | None = Form(None),
            use_ml: str = Form("true"), use_registry: str = Form("true")):
    if sample:
        if sample not in SAMPLE_INFO or not (SAMPLES / sample).exists():
            raise HTTPException(404, "No such sample.")
        name, data = sample, (SAMPLES / sample).read_bytes()
    elif file is not None:
        name, data = file.filename or "upload.pdf", file.file.read()
    else:
        raise HTTPException(400, "Send a file or a sample name.")
    return analyze_bytes(name, data, _flag(use_ml), _flag(use_registry))


class IdList(BaseModel):
    ids: list[str]


def assign_blame(results: list[dict], docs: dict[str, dict]) -> list[dict]:
    """When documents disagree, one confirmed by employer records clears itself and the
    rest are blamed; otherwise every document involved goes to review."""
    for c in results:
        c["documents"], c["severity"] = [], None
        if c["status"] != "fail":
            continue
        trusted = [n for n in c["involved"] if docs.get(n, {}).get("verification") == "pass"]
        suspects = [n for n in c["involved"] if n not in trusted]
        if trusted and suspects:
            c["documents"], c["severity"] = suspects, "high"
            c["message"] += (f". {trusted[0]} matches the employer's payroll records, so "
                             f"{' and '.join(suspects)} is the one that doesn't fit")
        else:
            c["documents"], c["severity"] = c["involved"], "review"
    return results


@app.post("/api/crosscheck")
def crosscheck(body: IdList):
    docs = [_cache[i] for i in body.ids if i in _cache]
    stubs = [(d["name"], d["stub"]) for d in docs if d["doc_type"] == "pay_stub"]
    statements = [(d["name"], d["stub"]) for d in docs if d["doc_type"] == "bank_statement"]
    return assign_blame(run_all(stubs, statements), {d["name"]: d for d in docs})


class Decision(BaseModel):
    id: str
    label: str           # "altered" or "genuine"


@app.post("/api/feedback")
def save_decision(body: Decision):
    doc = _cache.get(body.id)
    if doc is None or not doc.get("features"):
        raise HTTPException(404, "Check the document again before recording a decision.")
    if body.label not in ("altered", "genuine"):
        raise HTTPException(400, "Label must be 'altered' or 'genuine'.")
    feedback.save(doc["features"], 1 if body.label == "altered" else 0, body.id, doc["risk_score"])
    return {"saved": True}


if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="site")
else:
    @app.get("/", response_class=HTMLResponse)
    def no_frontend():
        return ("<p>The API is running. Build the website first: "
                "<code>cd frontend && npm install && npm run build</code></p>")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
