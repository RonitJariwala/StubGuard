"""Attack the detector the way an informed forger would, and measure what gets through.

Usage: python scripts/red_team.py --n 30
"""
from __future__ import annotations

import argparse
import copy
import io
import random
import sys
import tempfile
import zlib
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from reportlab.lib.pagesizes import letter  # noqa: E402
from reportlab.lib.utils import ImageReader  # noqa: E402
from reportlab.pdfgen import canvas  # noqa: E402

from stubguard.analyze import analyze_file  # noqa: E402
from stubguard.crosscheck import consecutive_stubs  # noqa: E402
from stubguard.verify import Registry  # noqa: E402
from synth.forge import (BROWSER, EDITORS, PAYROLL_PRODUCER, _sim_in_range, build_overlay,  # noqa: E402
                         forge_overlay_net, incremental_resave, set_meta, truth)

MATCHED = random.Random(0)
MATCHED.random = lambda: 0.0          # build_overlay then keeps alignment and size exact
from synth.payroll import random_profile, schedule, simulate  # noqa: E402
from synth.render import render  # noqa: E402

MAX = date(2026, 12, 16)


def real_and_fake(rng, mult):
    """A real stub, a recomputed one at a different salary, and the real stub before it."""
    prof = random_profile(rng)
    prof.pay_type, prof.hire_period = "salary", 1
    sched = schedule(2026, prof.frequency, prof.pay_lag_days)
    k = rng.choice([i + 1 for i, (_, _, p) in enumerate(sched) if p <= MAX and i >= 1])
    state = rng.getstate()
    real = simulate(copy.deepcopy(prof), 2026, k, rng)
    rng.setstate(state)
    prev = simulate(copy.deepcopy(prof), 2026, k - 1, rng)
    rng.setstate(state)
    fake = simulate(prof, 2026, k, rng, salary_override=prof.annual_salary * mult)
    real_and_fake.prev = prev
    return real, fake


def finish(d, rng, producer=None):
    tpl = getattr(finish, "tpl", None) or rng.choice("ABC")
    pdf, _ = render(d, tpl)
    prod = PAYROLL_PRODUCER[tpl] if producer is None else producer
    made = datetime.combine(d.pay_date, datetime.min.time()) - timedelta(hours=20)
    return set_meta(pdf, prod, prod, made)


def attack_recompute_all(rng):
    real, fake = real_and_fake(rng, rng.uniform(0.5, 0.75))
    return finish(fake, rng), truth(real)


def attack_fix_taxes_keep_ytd(rng, mult):
    real, fake = real_and_fake(rng, mult)
    for ln_f, ln_r in zip(fake.earnings + fake.deductions, real.earnings + real.deductions):
        ln_f.ytd = ln_r.ytd
    for k in ("gross", "total_ded", "net"):
        getattr(fake, k).ytd = getattr(real, k).ytd
    return finish(fake, rng), truth(real)


def attack_fix_taxes_and_ytd(rng):
    real, fake = real_and_fake(rng, rng.uniform(0.5, 0.75))
    pairs = list(zip(fake.earnings + fake.deductions, real.earnings + real.deductions))
    pairs += [(getattr(fake, k), getattr(real, k)) for k in ("gross", "total_ded", "net")]
    for f, r in pairs:                                   # YTD = real YTD + this period's change
        f.ytd = round(r.ytd + f.current - r.current, 2)
    return finish(fake, rng), truth(real)


def attack_perfect_overlay(rng):
    """Cover-and-retype with matched font, size and alignment."""
    prof = random_profile(rng)
    d = _sim_in_range(prof, 2026, rng, MAX)
    tpl = rng.choice("ABC")
    pdf, pos = render(d, tpl)
    made = datetime.combine(d.pay_date, datetime.min.time())
    pdf = set_meta(pdf, PAYROLL_PRODUCER[tpl], PAYROLL_PRODUCER[tpl], made)
    edits = [(pos["net:current"], f"{d.net.current * 0.6:,.2f}")]
    overlay = build_overlay(edits, MATCHED, match_font=True)
    return incremental_resave(pdf, rng.choice(EDITORS), made + timedelta(days=3), overlay), truth(d)


def attack_strip_metadata(rng):
    real, fake = real_and_fake(rng, rng.uniform(0.5, 0.75))
    return finish(fake, rng, producer=""), truth(real)


def attack_rasterize(rng):
    """Edit, then turn the PDF into a picture so no text layer is left to inspect."""
    import pypdfium2 as pdfium
    pdf, meta = forge_overlay_net(rng, 2026, MAX)
    img = pdfium.PdfDocument(pdf)[0].render(scale=200 / 72).to_pil().convert("RGB")
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    c.drawImage(ImageReader(img), 0, 0, *letter)
    c.showPage()
    c.save()
    prod, cre = rng.choice(BROWSER)
    return set_meta(buf.getvalue(), prod, cre, datetime(2026, 11, 1)), meta["truth"]


ATTACKS = {
    "Recompute everything at a lower salary": attack_recompute_all,
    "Lower pay, fix taxes, leave YTD alone": lambda r: attack_fix_taxes_keep_ytd(r, r.uniform(0.5, 0.75)),
    "Raise pay, fix taxes, leave YTD alone": lambda r: attack_fix_taxes_keep_ytd(r, r.uniform(1.4, 2.0)),
    "Lower pay, fix taxes and YTD": attack_fix_taxes_and_ytd,
    "Cover and retype, perfectly matched": attack_perfect_overlay,
    "Recompute and strip metadata": attack_strip_metadata,
    "Edit, then flatten to an image": attack_rasterize,
}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--threshold", type=int, default=30)
    a = ap.parse_args(argv)
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for name, fn in ATTACKS.items():
            rng = random.Random(zlib.crc32(name.encode()))
            alone = verified = paired = tried = 0
            for i in range(a.n):
                real_and_fake.prev = None
                pdf, t = fn(rng)
                p = Path(tmp) / f"a{i}.pdf"
                p.write_bytes(pdf)
                r = analyze_file(p)
                alone += r.risk_score >= a.threshold
                verified += analyze_file(p, registry=Registry.from_truths([t])).risk_score >= a.threshold
                prev = real_and_fake.prev
                if prev is not None:                 # the genuine stub before it, already on file
                    tried += 1
                    q = Path(tmp) / f"p{i}.pdf"
                    q.write_bytes(finish(prev, random.Random(i)))
                    chain = consecutive_stubs([("previous", analyze_file(q).stub), ("submitted", r.stub)])
                    paired += r.risk_score >= a.threshold or any(c["status"] == "fail" for c in chain)
            with_prev = f"{paired / tried:6.0%}" if tried else "     -"
            rows.append((name, alone / a.n, paired / tried if tried else None, verified / a.n))
            print(f"{name:42} document only {alone / a.n:6.0%}   with previous stub {with_prev}   "
                  f"with employer records {verified / a.n:6.0%}")
    return rows


if __name__ == "__main__":
    main()
