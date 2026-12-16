"""Write a small set of named demo documents to samples/.

    python scripts/make_samples.py
"""
from __future__ import annotations

import random
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from synth.forge import FORGERIES, make_genuine  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "samples"
MAX_DATE = date(2026, 12, 16)


def first(fn, want: dict, seed: int):
    rng = random.Random(seed)
    for _ in range(400):
        pdf, meta = fn(rng, 2026, MAX_DATE)
        if all(meta.get(k) == v for k, v in want.items()):
            return pdf
    raise RuntimeError(f"no sample matching {want}")


def main():
    OUT.mkdir(exist_ok=True)
    specs = {
        "genuine_payroll_export.pdf": (make_genuine, {"variant": "payroll_export"}),
        "genuine_resaved_by_applicant.pdf": (make_genuine, {"variant": "benign_resave"}),
        "forged_net_pay_covered_and_retyped.pdf": (FORGERIES["overlay_net"], {}),
        "forged_pay_inflated_math_balanced.pdf": (FORGERIES["overlay_consistent"], {}),
        "forged_edited_in_pdf_editor.pdf": (FORGERIES["clean_edit"], {"variant": "with_history"}),
        "forged_edited_then_printed.pdf": (FORGERIES["clean_edit"], {"variant": "flattened"}),
        "forged_ai_generated.pdf": (FORGERIES["regen_naive"], {}),
        "forged_careful_regeneration.pdf": (FORGERIES["regen_careful"], {"tells": "none"}),
    }
    for i, (name, (fn, want)) in enumerate(specs.items()):
        (OUT / name).write_bytes(first(fn, want, seed=100 + i))
        print("wrote", name)
    make_scans()


def make_scans():
    """A phone-photo-like JPEG of a genuine stub, and the same image with net pay
    painted over and retyped (the image-editor version of the PDF edit)."""
    import pypdfium2 as pdfium
    from PIL import Image, ImageDraw, ImageFont

    from synth.payroll import random_profile, simulate
    from synth.render import render

    rng = random.Random(21)
    d = simulate(random_profile(rng), 2026, 10, rng)
    pdf, pos = render(d, "A")
    scale = 200 / 72
    img = pdfium.PdfDocument(pdf)[0].render(scale=scale).to_pil().convert("RGB")
    img.save(OUT / "genuine_scan.jpg", quality=75)
    im = Image.open(OUT / "genuine_scan.jpg").convert("RGB")
    p = pos["net:current"]
    draw = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", int(p.size * scale))
    except OSError:
        font = ImageFont.load_default()
    x1, base = p.x * scale, (792 - p.y) * scale
    draw.rectangle([x1 - 130, base - p.size * scale - 4, x1 + 4, base + 6], fill="white")
    new = f"{d.net.current * 1.8:,.2f}"
    draw.text((x1 - draw.textlength(new, font=font), base - p.size * scale * 0.95), new,
              fill="black", font=font)
    im.save(OUT / "forged_scan_net_pay_painted.jpg", quality=95)
    print("wrote genuine_scan.jpg, forged_scan_net_pay_painted.jpg")


if __name__ == "__main__":
    main()
