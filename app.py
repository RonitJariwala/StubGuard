"""StubGuard web app: JSON API plus the React frontend. Run with: python app.py"""

from __future__ import annotations

import hashlib
import logging
import multiprocessing as mp
import os
import pickle
import re
import tempfile
import time
from collections import defaultdict, deque
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from concurrent.futures.process import BrokenProcessPool
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from stubguard import feedback, service
from stubguard.analyze import load_model
from stubguard.crosscheck import run_all
from stubguard.extract import tesseract_available

ROOT = Path(__file__).resolve().parent
SAMPLES = ROOT / "samples"
REGISTRY = SAMPLES / "registry.json"
DIST = ROOT / "frontend" / "dist"
TYPES = {".pdf", ".png", ".jpg", ".jpeg"}

MAX_BYTES = int(float(os.environ.get("STUBGUARD_MAX_MB", "20")) * 1024 * 1024)
TIMEOUT = float(os.environ.get("STUBGUARD_TIMEOUT", "30"))  # seconds per document
WORKERS = int(os.environ.get("STUBGUARD_WORKERS", str(min(4, os.cpu_count() or 2))))
RATE = int(os.environ.get("STUBGUARD_RATE", "120"))  # checks per client per minute
CACHE = Path(os.environ.get("STUBGUARD_CACHE_DIR", Path(tempfile.gettempdir()) / "stubguard-cache"))
CACHE_ITEMS = int(os.environ.get("STUBGUARD_CACHE_ITEMS", "500"))

log = logging.getLogger("stubguard")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

SAMPLE_INFO = {
    "genuine_payroll_export.pdf": ("genuine", "Payroll export", "Straight from the payroll system."),
    "genuine_resaved_by_applicant.pdf": (
        "genuine",
        "Re-saved by the applicant",
        "Saved again in a PDF editor, numbers untouched.",
    ),
    "genuine_scan.jpg": ("genuine", "Photo of a pay stub", "Read with OCR."),
    "genuine_bank_statement.pdf": ("genuine", "Bank statement", "Every balance reconciles."),
    "forged_net_pay_covered_and_retyped.pdf": (
        "altered",
        "Net pay covered and retyped",
        "White box over the real number.",
    ),
    "forged_income_lowered.pdf": ("altered", "Income lowered", "Pay reduced to qualify, taxes left alone."),
    "forged_pay_inflated_math_balanced.pdf": (
        "altered",
        "Pay raised, math balanced",
        "Net still equals gross minus deductions.",
    ),
    "forged_edited_in_pdf_editor.pdf": (
        "altered",
        "Edited in a PDF editor",
        "The original version is still inside the file.",
    ),
    "forged_edited_then_printed.pdf": ("altered", "Edited, then printed to PDF", "Edit history erased."),
    "forged_ai_generated.pdf": ("altered", "AI-generated", "Plausible layout, impossible numbers."),
    "forged_careful_regeneration.pdf": (
        "altered",
        "Careful regeneration",
        "Correct math; only employer records catch it.",
    ),
    "forged_scan_net_pay_painted.jpg": ("altered", "Photo with net pay painted over", "Edited in an image editor."),
    "forged_bank_deposit_lowered.pdf": ("altered", "Bank deposit lowered", "Balances no longer add up."),
    "case_pay_stub.pdf": ("case", "Jasmine: pay stub", "Paid 10/09/2026."),
    "case_bank_statement.pdf": ("case", "Jasmine: bank statement", "October, includes that paycheck."),
    "case_bank_statement_deposit_removed.pdf": (
        "case",
        "Jasmine: statement, deposit removed",
        "Re-balanced so it looks consistent on its own.",
    ),
    "pair_earlier_pay_stub.pdf": ("case", "Marcus: pay stub", "Paid 09/11/2026."),
    "pair_later_pay_stub_raised.pdf": (
        "case",
        "Marcus: next pay stub, pay raised",
        "Taxes fixed, year-to-date left alone. Passes on its own.",
    ),
}


class Store:
    """Results and page images on disk, keyed by the document's hash. Survives restarts and is
    shared by every worker on the machine. Holds only what this server wrote."""

    def __init__(self, root: Path, max_items: int):
        self.root, self.max_items = root, max_items
        root.mkdir(parents=True, exist_ok=True, mode=0o700)

    def _dir(self, doc_id: str) -> Path:
        return self.root / doc_id

    def put(self, doc_id: str, record: dict, page_png: bytes, original_png: bytes | None) -> None:
        d = self._dir(doc_id)
        d.mkdir(exist_ok=True)
        (d / "page.png").write_bytes(page_png)
        if original_png:
            (d / "original.png").write_bytes(original_png)
        tmp = d / "record.tmp"
        tmp.write_bytes(pickle.dumps(record))
        tmp.replace(d / "record.pkl")
        self._evict()

    def record(self, doc_id: str) -> dict | None:
        p = self._dir(doc_id) / "record.pkl"
        return pickle.loads(p.read_bytes()) if p.exists() else None

    def image(self, doc_id: str, which: str) -> Path | None:
        p = self._dir(doc_id) / f"{which}.png"
        return p if p.exists() else None

    def _evict(self) -> None:
        dirs = sorted((d for d in self.root.iterdir() if d.is_dir()), key=lambda d: d.stat().st_mtime)
        for d in dirs[: max(0, len(dirs) - self.max_items)]:
            for f in d.iterdir():
                f.unlink(missing_ok=True)
            d.rmdir()


store = Store(CACHE, CACHE_ITEMS)

_pool: ProcessPoolExecutor | None = None
_pool_lock = Lock()


def pool() -> ProcessPoolExecutor:
    global _pool
    with _pool_lock:
        if _pool is None:
            _pool = ProcessPoolExecutor(
                max_workers=WORKERS, mp_context=mp.get_context("spawn"), initializer=service.init_worker
            )
        return _pool


def reset_pool() -> None:
    """Kill every worker (one may be stuck on a malicious file) and start fresh next time."""
    global _pool
    with _pool_lock:
        if _pool is not None:
            for proc in list(getattr(_pool, "_processes", {}).values()):
                proc.kill()
            _pool.shutdown(wait=False, cancel_futures=True)
            _pool = None


def isolated(fn, *args):
    try:
        return pool().submit(fn, *args).result(timeout=TIMEOUT)
    except FutureTimeout:
        reset_pool()
        raise HTTPException(
            504, f"Checking this file took longer than {TIMEOUT:g} seconds, so it was stopped."
        ) from None
    except BrokenProcessPool:
        reset_pool()
        raise HTTPException(500, "The checker stopped unexpectedly while reading this file.") from None
    except service.Rejected as exc:
        raise HTTPException(422, str(exc)) from None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    pool().submit(service.ping)  # start workers before the first upload
    yield
    reset_pool()


app = FastAPI(title="StubGuard", version="2.1", lifespan=lifespan)

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
    "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; "
    "frame-ancestors 'none'"
)
_hits: dict[str, deque] = defaultdict(deque)


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.url.path == "/api/analyze" and request.method == "POST":
        size = request.headers.get("content-length")
        if size and size.isdigit() and int(size) > MAX_BYTES + 64 * 1024:
            return JSONResponse({"detail": f"Files must be under {MAX_BYTES // (1024 * 1024)} MB."}, status_code=413)
        who = request.client.host if request.client else "unknown"
        now, q = time.monotonic(), _hits[who]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= RATE:
            return JSONResponse(
                {"detail": "Too many documents at once. Wait a minute and try again."},
                status_code=429,
                headers={"Retry-After": "60"},
            )
        q.append(now)
    response = await call_next(request)
    h = response.headers
    h.setdefault("X-Content-Type-Options", "nosniff")
    h.setdefault("Referrer-Policy", "no-referrer")
    h.setdefault("X-Frame-Options", "DENY")
    h.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if not request.url.path.startswith(("/docs", "/redoc", "/openapi.json")):
        h.setdefault("Content-Security-Policy", CSP)
    return response


def read_limited(upload: UploadFile) -> bytes:
    chunks, total = [], 0
    while chunk := upload.file.read(1024 * 1024):
        total += len(chunk)
        if total > MAX_BYTES:
            raise HTTPException(413, f"Files must be under {MAX_BYTES // (1024 * 1024)} MB.")
        chunks.append(chunk)
    return b"".join(chunks)


def check(name: str, data: bytes, use_ml: bool, use_registry: bool) -> dict:
    suffix = Path(name).suffix.lower()
    if suffix not in TYPES:
        raise HTTPException(415, "Upload a PDF, PNG or JPG file.")
    if not data:
        raise HTTPException(400, "The file is empty.")
    if not service.sniff(suffix, data[:1024]):
        raise HTTPException(415, f"This file isn't really a {suffix[1:].upper()}, so it can't be checked.")
    registry = str(REGISTRY) if use_registry and REGISTRY.exists() else None
    started = time.monotonic()
    out = isolated(service.analyze_document, name, data, use_ml, registry)
    doc_id = hashlib.sha256(data).hexdigest()
    store.put(doc_id, out["record"], out["page_png"], out["original_png"])
    payload = out["payload"]
    payload["id"] = doc_id
    payload["page"]["image"] = f"/api/documents/{doc_id}/page.png"
    if payload["original"]:
        payload["original"]["image"] = f"/api/documents/{doc_id}/original.png"
    log.info(
        "checked %s %s risk=%s band=%s in %.0f ms",
        doc_id[:10],
        payload["doc_type"],
        payload["risk_score"],
        payload["risk_band"],
        (time.monotonic() - started) * 1000,
    )
    return payload


def _flag(v: str) -> bool:
    return str(v).lower() in ("1", "true", "yes", "on")


@app.get("/api/health")
def health():
    return {"status": "ok"}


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


@app.get("/api/documents/{doc_id}/{which}.png")
def document_image(doc_id: str, which: str):
    if not re.fullmatch(r"[0-9a-f]{64}", doc_id) or which not in ("page", "original"):
        raise HTTPException(404, "No such image.")
    path = store.image(doc_id, which)
    if path is None:
        raise HTTPException(404, "This image has expired. Check the document again.")
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "private, max-age=86400, immutable"})


@app.post("/api/analyze")
def analyze(
    file: UploadFile | None = File(None),
    sample: str | None = Form(None),
    use_ml: str = Form("true"),
    use_registry: str = Form("true"),
):
    if sample:
        if sample not in SAMPLE_INFO or not (SAMPLES / sample).exists():
            raise HTTPException(404, "No such sample.")
        name, data = sample, (SAMPLES / sample).read_bytes()
    elif file is not None:
        name, data = Path(file.filename or "upload.pdf").name, read_limited(file)
    else:
        raise HTTPException(400, "Send a file or a sample name.")
    return check(name, data, _flag(use_ml), _flag(use_registry))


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
            c["message"] += (
                f". {trusted[0]} matches the employer's payroll records, so "
                f"{' and '.join(suspects)} is the one that doesn't fit"
            )
        else:
            c["documents"], c["severity"] = c["involved"], "review"
    return results


@app.post("/api/crosscheck")
def crosscheck(body: IdList):
    docs = [r for r in (store.record(i) for i in body.ids[:200] if re.fullmatch(r"[0-9a-f]{64}", i)) if r]
    stubs = [(d["name"], d["stub"]) for d in docs if d["doc_type"] == "pay_stub"]
    statements = [(d["name"], d["stub"]) for d in docs if d["doc_type"] == "bank_statement"]
    return assign_blame(run_all(stubs, statements), {d["name"]: d for d in docs})


class Decision(BaseModel):
    id: str
    label: str


@app.post("/api/feedback")
def save_decision(body: Decision):
    doc = store.record(body.id) if re.fullmatch(r"[0-9a-f]{64}", body.id) else None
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
        return (
            "<p>The API is running. Build the website first: "
            "<code>cd frontend && npm install && npm run build</code></p>"
        )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))