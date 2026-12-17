"""Check that every StubGuard file is the latest version. Run: python check_setup.py"""
import importlib
import inspect
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
CHECKS = [
    ("stubguard/models.py", "stubguard.models", lambda m: "employee_id" in m.PayStub.__dataclass_fields__),
    ("stubguard/extract.py", "stubguard.extract", lambda m: hasattr(m, "split_segments") and "employee_id" in inspect.getsource(m)),
    ("stubguard/rules.py", "stubguard.rules", lambda m: hasattr(m, "base_pay_line")),
    ("stubguard/forensics.py", "stubguard.forensics", lambda m: hasattr(m, "previous_revision_bytes")),
    ("stubguard/features.py", "stubguard.features", lambda m: "chk:forensics.revision_diff" in m.feature_names()),
    ("stubguard/analyze.py", "stubguard.analyze", lambda m: "registry" in inspect.signature(m.analyze_file).parameters),
    ("stubguard/verify.py", "stubguard.verify", lambda m: hasattr(m, "Registry")),
    ("stubguard/bank.py", "stubguard.bank", lambda m: hasattr(m, "parse_statement")),
    ("stubguard/crosscheck.py", "stubguard.crosscheck", lambda m: hasattr(m, "same_person")),
    ("stubguard/feedback.py", "stubguard.feedback", lambda m: hasattr(m, "save")),
    ("stubguard/constants.py", "stubguard.constants", lambda m: 2027 in m.SS_WAGE_BASE),
    ("synth/payroll.py", "synth.payroll", lambda m: hasattr(m, "simulate")),
    ("synth/render.py", "synth.render", lambda m: "overrides" in inspect.signature(m.render).parameters),
    ("synth/forge.py", "synth.forge", lambda m: hasattr(m, "strip_meta") and hasattr(m, "edit_factor")),
    ("synth/bank.py", "synth.bank", lambda m: "paychecks" in inspect.signature(m.simulate).parameters),
    ("synth/generate.py", "synth.generate", lambda m: hasattr(m, "covered")),
    ("scripts/build_features.py", "scripts.build_features", lambda m: "registry" in inspect.signature(m.featurize).parameters),
    ("scripts/train.py", "scripts.train", lambda m: hasattr(m, "FEEDBACK_WEIGHT")),
    ("scripts/make_samples.py", "scripts.make_samples", lambda m: hasattr(m, "make_case")),
    ("scripts/red_team.py", "scripts.red_team", lambda m: hasattr(m, "ATTACKS")),
    ("scripts/evaluate_bank.py", "scripts.evaluate_bank", lambda m: hasattr(m, "main")),
]
FILES = {
    "app.py": "reviewer_decision", "tests/test_new_features.py": "test_crosscheck",
    ".github/workflows/tests.yml": "pytest", "packages.txt": "tesseract", "samples/registry.json": "employees",
}
bad = []
for path, mod, ok in CHECKS:
    try:
        good = ok(importlib.import_module(mod))
    except Exception as exc:
        good, why = False, f"{type(exc).__name__}: {exc}"
    else:
        why = "" if good else "outdated"
    print(f"{'OK     ' if good else 'REPLACE'} {path} {why}")
    bad += [] if good else [path]
for path, marker in FILES.items():
    p = Path(path)
    good = p.exists() and marker in p.read_text(errors="ignore")
    print(f"{'OK     ' if good else 'REPLACE'} {path} {'' if good else ('missing' if not p.exists() else 'outdated')}")
    bad += [] if good else [path]
n = len(list(Path("samples").glob("*"))) if Path("samples").exists() else 0
print(f"{'OK     ' if n == 17 else 'CHECK  '} samples/ has {n} files (expected 17)")
print("\nAll files are up to date." if not bad else f"\n{len(bad)} file(s) to replace: " + ", ".join(bad))