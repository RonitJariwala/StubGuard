"""Write the demo documents in samples/."""
from __future__ import annotations

import random
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from stubguard.verify import Registry  # noqa: E402
from synth.forge import FORGERIES, make_genuine  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "samples"
MAX_DATE = date(2026, 12, 16)


def first(fn, want: dict, seed: int):
    rng = random.Random(seed)
    for _ in range(400):
        pdf, meta = fn(rng, 2026, MAX_DATE)
        if all(meta.get(k) == v for k, v in want.items()):
            return pdf, meta
    raise RuntimeError(f"no sample matching {want}")


def main():
    OUT.mkdir(exist_ok=True)
    specs = {
        "genuine_payroll_export.pdf": (make_genuine, {"variant": "payroll_export"}),
        "genuine_resaved_by_applicant.pdf": (make_genuine, {"variant": "benign_resave"}),
        "forged_net_pay_covered_and_retyped.pdf": (FORGERIES["overlay_net"], {"direction": "up"}),
        "forged_income_lowered.pdf": (FORGERIES["overlay_consistent"], {"direction": "down"}),
        "forged_pay_inflated_math_balanced.pdf": (FORGERIES["overlay_consistent"], {"direction": "up"}),
        "forged_edited_in_pdf_editor.pdf": (FORGERIES["clean_edit"], {"variant": "with_history"}),
        "forged_edited_then_printed.pdf": (FORGERIES["clean_edit"], {"variant": "flattened"}),
        "forged_ai_generated.pdf": (FORGERIES["regen_naive"], {}),
        "forged_careful_regeneration.pdf": (FORGERIES["regen_careful"], {"tells": "none"}),
    }
    truths = []
    for i, (name, (fn, want)) in enumerate(specs.items()):
        pdf, meta = first(fn, want, seed=100 + i)
        (OUT / name).write_bytes(pdf)
        if meta.get("truth"):
            truths.append(meta["truth"])
        print("wrote", name)
    truths.append(make_case())
    make_pair()            # this employer is deliberately left out of the registry
    make_bank()
    truths.append(make_scans())
    Registry.from_truths(truths).save(OUT / "registry.json")
    print("wrote registry.json")


def make_case():
    """One person's pay stub, their bank statement, and a copy with that paycheck deleted."""
    import copy
    from datetime import datetime, timedelta

    from synth import bank
    from synth.forge import BROWSER, PAYROLL_PRODUCER, set_meta, truth
    from synth.payroll import random_profile, schedule, simulate
    from synth.render import render

    rng = random.Random(77)
    prof = random_profile(rng)
    prof.frequency, prof.pay_type, prof.hire_period = "biweekly", "salary", 1
    sched = schedule(2026, "biweekly", prof.pay_lag_days)
    october = [i + 1 for i, (_, _, p) in enumerate(sched) if p.month == 10]
    stubs = [simulate(prof, 2026, n, random.Random(n)) for n in october]
    pdf, _ = render(stubs[0], "A")
    made = datetime.combine(stubs[0].pay_date, datetime.min.time()) - timedelta(hours=20)
    (OUT / "case_pay_stub.pdf").write_bytes(set_meta(pdf, PAYROLL_PRODUCER["A"], PAYROLL_PRODUCER["A"], made))

    checks = [(s.pay_date, s.net.current, prof.employer) for s in stubs]
    st = bank.simulate(rng, 2026, 10, paychecks=checks, holder=prof.employee)
    pdf, _ = bank.render(st)
    when = datetime(2026, 11, 2, 9)
    (OUT / "case_bank_statement.pdf").write_bytes(set_meta(pdf, bank.BANK_PRODUCER, bank.BANK_PRODUCER, when))
    edited = copy.deepcopy(st)
    edited.txns = [t for t in edited.txns if not (t.day == stubs[0].pay_date and "PAYROLL" in t.desc)]
    edited.rebalance()
    pdf, _ = bank.render(edited)
    prod, cre = BROWSER[0]
    (OUT / "case_bank_statement_deposit_removed.pdf").write_bytes(set_meta(pdf, prod, cre, when + timedelta(days=5)))
    print("wrote case_pay_stub.pdf, case_bank_statement.pdf, case_bank_statement_deposit_removed.pdf")
    return truth(stubs[0])


def make_pair():
    """Two consecutive pay stubs for one person; the later one has its pay raised with taxes
    recomputed and YTD left alone. Picked so it scores low on its own."""
    import copy
    import tempfile
    from datetime import datetime, timedelta

    from stubguard.analyze import analyze_file
    from synth.forge import PAYROLL_PRODUCER, set_meta
    from synth.payroll import random_profile, schedule, simulate
    from synth.render import render

    def save(d, name):
        pdf, _ = render(d, "B")
        made = datetime.combine(d.pay_date, datetime.min.time()) - timedelta(hours=20)
        (OUT / name).write_bytes(set_meta(pdf, PAYROLL_PRODUCER["B"], PAYROLL_PRODUCER["B"], made))

    for seed in range(500, 900):
        rng = random.Random(seed)
        prof = random_profile(rng)
        prof.employee, prof.frequency, prof.pay_type, prof.hire_period = "Marcus T. Lee", "biweekly", "salary", 1
        sched = schedule(2026, "biweekly", prof.pay_lag_days)
        k = next(i + 1 for i, (_, _, p) in enumerate(sched) if p.month == 9)
        state = rng.getstate()
        earlier = simulate(prof, 2026, k, rng)
        rng.setstate(state)
        later = simulate(prof, 2026, k + 1, rng)
        rng.setstate(state)
        fake = simulate(copy.deepcopy(prof), 2026, k + 1, rng, salary_override=prof.annual_salary * 1.6)
        for f, r in zip(fake.earnings + fake.deductions, later.earnings + later.deductions):
            f.ytd = r.ytd
        for key in ("gross", "total_ded", "net"):
            getattr(fake, key).ytd = getattr(later, key).ytd
        with tempfile.TemporaryDirectory() as tmp:
            save(fake, "pair_later_pay_stub_raised.pdf")
            if analyze_file(OUT / "pair_later_pay_stub_raised.pdf").risk_score < 30:
                save(earlier, "pair_earlier_pay_stub.pdf")
                print(f"wrote pair_earlier_pay_stub.pdf ({earlier.pay_date}), "
                      f"pair_later_pay_stub_raised.pdf ({fake.pay_date}), seed {seed}")
                return
    raise RuntimeError("no low-scoring pair found")


def make_bank():
    from synth import bank
    pdf, _ = first(lambda r, y, m: bank.make_genuine(r, y, 9), {"variant": "bank_download"}, seed=300)
    (OUT / "genuine_bank_statement.pdf").write_bytes(pdf)
    pdf, _ = first(lambda r, y, m: bank.forge_deposit_overlay(r, y, 8), {}, seed=301)
    (OUT / "forged_bank_deposit_lowered.pdf").write_bytes(pdf)
    print("wrote genuine_bank_statement.pdf, forged_bank_deposit_lowered.pdf")


def make_scans():
    """Genuine JPEG scan, plus a copy with net pay painted over."""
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
    from synth.forge import truth
    return truth(d)


if __name__ == "__main__":
    main()
