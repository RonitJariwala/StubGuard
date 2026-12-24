"""Document analysis as run inside a worker process.

Everything here is picklable in and out, so app.py can run it in a separate process and
kill that process if a malicious file makes parsing hang.
"""

from __future__ import annotations

import io
import os
import tempfile
import warnings
from pathlib import Path

MAX_PIXELS = 40_000_000  # larger images are refused (decompression bombs)
MAX_PAGE_POINTS = 2_000  # about 28 inches; real documents are far smaller
SIGNATURES = {
    ".pdf": (b"%PDF-",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
}


class Rejected(Exception):
    """The file can't be checked; the message is safe to show to the user."""


def init_worker() -> None:
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    warnings.simplefilter("error", Image.DecompressionBombWarning)


def ping() -> bool:
    return True


def sniff(suffix: str, head: bytes) -> bool:
    """Check the file's first bytes match its extension; a PDF may have junk before %PDF-."""
    sigs = SIGNATURES.get(suffix, ())
    if suffix == ".pdf":
        return b"%PDF-" in head[:1024]
    return any(head.startswith(s) for s in sigs)


def render_page(data: bytes, suffix: str) -> tuple[bytes, float, float]:
    """PNG of the first page, plus its size in the units the highlight boxes use."""
    from PIL import Image

    buf = io.BytesIO()
    if suffix == ".pdf":
        import pypdfium2 as pdfium

        page = pdfium.PdfDocument(data)[0]
        w, h = page.get_size()
        if max(w, h) > MAX_PAGE_POINTS:
            raise Rejected("This PDF's page is far larger than any real document.")
        page.render(scale=2).to_pil().convert("RGB").save(buf, format="PNG", optimize=True)
        return buf.getvalue(), w, h
    img = Image.open(io.BytesIO(data)).convert("RGB")
    w, h = img.size
    if w > 1600:
        img = img.resize((1600, round(h * 1600 / w)))
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue(), w, h


def analyze_document(name: str, data: bytes, use_ml: bool, registry: str | None) -> dict:
    from PIL import Image

    from .analyze import analyze_file
    from .forensics import previous_revision_bytes

    suffix = Path(name).suffix.lower()
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as fh:
        fh.write(data)
        tmp = fh.name
    try:
        r = analyze_file(tmp, use_ml=use_ml, registry=registry)
        page_png, w, h = render_page(data, suffix)
    except Rejected:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise Rejected("This image is too large to check.") from None
    except Exception as exc:
        raise Rejected(
            f"Couldn't read this file ({type(exc).__name__}). Try a PDF exported from the payroll "
            "or bank site, or a sharp, well-lit photo."
        ) from exc
    finally:
        os.unlink(tmp)

    m = r.metrics
    marks = m.get("highlights", [])
    reasons = [
        {
            "n": n,
            "check_id": f.check_id,
            "category": f.category,
            "status": f.status,
            "message": f.message,
            "boxes": [x["box"] for x in marks if x["n"] == n],
        }
        for n, f in enumerate(r.flagged, start=1)
    ]
    original = original_png = None
    rev = next((f for f in r.flagged if f.check_id == "forensics.revision_diff"), None)
    prev = previous_revision_bytes(data) if rev is not None and suffix == ".pdf" else None
    if prev and rev is not None:
        original_png, ow, oh = render_page(prev, ".pdf")
        original = {
            "width": ow,
            "height": oh,
            "changes": [
                {"before": c["before"], "after": c["after"], "box": c.get("box")} for c in rev.detail.get("changes", [])
            ],
        }
    doc_type = m.get("doc_type", "pay_stub")
    payload = {
        "name": name,
        "doc_type": doc_type,
        "risk_score": r.risk_score,
        "risk_band": r.risk_band,
        "ml_probability": r.ml_probability,
        "verification": m.get("verification"),
        "registry_used": registry is not None,
        "coverage": m.get("coverage"),
        "reasons": reasons,
        "checks": [
            {"check_id": f.check_id, "category": f.category, "status": f.status, "message": f.message}
            for f in r.findings
        ],
        "extracted": r.stub.to_dict(),
        "page": {"width": w, "height": h},
        "original": original,
        "decision_allowed": doc_type == "pay_stub" and bool(m.get("features")),
    }
    record = {
        "name": name,
        "doc_type": doc_type,
        "stub": r.stub,
        "features": m.get("features"),
        "risk_score": r.risk_score,
        "verification": m.get("verification"),
    }
    return {"payload": payload, "record": record, "page_png": page_png, "original_png": original_png}