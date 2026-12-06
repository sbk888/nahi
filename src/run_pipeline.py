"""
HighwayGuard AI - run the full validation pipeline in the correct order.

Usage:
    python src/run_pipeline.py                # extract + validate + report
    python src/run_pipeline.py --skip-extract # reuse data/processed/*.json

Stale outputs are removed first, so the dashboard never shows results from
an earlier run. The Streamlit app can import run_pipeline() directly.
"""

import subprocess
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = BASE_DIR / "src"
OBS_DIR = BASE_DIR / "outputs" / "observations"

STEPS = [
    ("Extract PDFs", "extractor.py", True),
    ("TCS schedule validation", "tcs_validator.py", False),
    ("Drawing reference inspection", "drawing_reference_inspector.py", False),
    ("Schedule-to-drawing matching", "cross_document_validator.py", False),
    ("Plan & Profile chainage check", "plan_profile_validator.py", False),
    ("Unmatched chainage investigation",
     "investigate_unmatched_chainages.py", False),
    ("Nearest chainage analysis", "nearest_chainage_analyzer.py", False),
    ("Chainage context evidence", "inspect_chainage_context.py", False),
    ("Chainage classification", "chainage_evidence_classifier.py", False),
    ("Schedule consistency validation",
     "schedule_consistency_validator.py", False),
    ("Schedule B cross-checks", "schedule_b_validator.py", False),
    ("Alignment (KMZ) checks", "alignment_validator.py", False),
    ("Curve report checks", "curve_report_validator.py", False),
    ("Cost estimate checks", "estimate_validator.py", False),
    ("Engineering observations", "validator.py", False),
    ("Consolidated report", "report_generator.py", False),
]


def clear_stale_outputs():
    for path in OBS_DIR.glob("*.json"):
        path.unlink()
    for path in OBS_DIR.glob("*.csv"):
        path.unlink()


def run_pipeline(skip_extract=False, timeout=900, log=print):
    """Run every step. Returns a list of result dicts."""

    clear_stale_outputs()
    results = []

    for label, script, is_extract in STEPS:

        if is_extract and skip_extract:
            results.append({"step": label, "status": "SKIPPED",
                            "seconds": 0, "output": ""})
            continue

        started = time.time()
        log(f"> {label} ...")

        proc = subprocess.run(
            [sys.executable, str(SRC_DIR / script)],
            cwd=str(BASE_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )

        ok = proc.returncode == 0
        results.append({
            "step": label,
            "status": "OK" if ok else "FAILED",
            "seconds": round(time.time() - started, 1),
            "output": (proc.stdout or "") + (proc.stderr or ""),
        })

        if not ok:
            log(f"  FAILED: {label}")
            break

    return results


if __name__ == "__main__":
    skip = "--skip-extract" in sys.argv
    outcome = run_pipeline(skip_extract=skip)
    print("\n" + "=" * 60)
    for item in outcome:
        print(f"{item['status']:8} {item['seconds']:>6}s  {item['step']}")
    failed = [item for item in outcome if item["status"] == "FAILED"]
    if failed:
        print("\n" + failed[0]["output"][-1500:])
        raise SystemExit(1)
    print("PIPELINE COMPLETED")
