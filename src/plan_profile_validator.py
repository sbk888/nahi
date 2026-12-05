
import json
import re
import sys

from pathlib import Path


# --------------------------------------------------
# PROJECT DIRECTORIES
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

SCHEDULE_FILE = (
    BASE_DIR
    / "outputs"
    / "observations"
    / "tcs_sections.json"
)

PLAN_FILE = (
    BASE_DIR
    / "data"
    / "processed"
    / "NH 753B - Plan & Profile.json"
)

OUTPUT_FILE = (
    BASE_DIR
    / "outputs"
    / "observations"
    / "plan_profile_findings.json"
)

MAIN_PAGE_START = 2
MAIN_PAGE_END = 60


# --------------------------------------------------
# CHAINAGE PATTERN
# --------------------------------------------------

CHAINAGE_PATTERN = re.compile(
    r"(?<!\d)(\d{1,3})\s*\+\s*"
    r"(\d{1,3}(?:\.\d+)?)(?!\d)"
)


# --------------------------------------------------
# CHAINAGE CONVERSION
# --------------------------------------------------

def chainage_to_metres(value):
    """Convert chainage such as 116+670 or 116+670.00 to metres."""

    match = re.fullmatch(
        r"\s*(\d{1,3})\s*\+\s*(\d{1,3}(?:\.\d+)?)\s*",
        str(value)
    )

    if not match:
        raise ValueError(f"Invalid chainage format: {value}")

    km = int(match.group(1))
    metres = float(match.group(2))

    return km * 1000 + metres


# --------------------------------------------------
# JSON LOADING
# --------------------------------------------------

def load_json(path):
    """Load JSON from a project file."""

    if not path.exists():
        raise FileNotFoundError(
            f"Required file not found: {path}"
        )

    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


# --------------------------------------------------
# LOAD PLAN & PROFILE PAGES
# --------------------------------------------------

def load_pages():

    document = load_json(PLAN_FILE)

    if isinstance(document, dict):
        pages = document.get("pages", [])

    elif isinstance(document, list):
        pages = document

    else:
        raise ValueError(
            "Unexpected Plan & Profile JSON structure."
        )

    if not isinstance(pages, list) or not pages:
        raise ValueError(
            "No Plan & Profile pages found."
        )

    return pages


# --------------------------------------------------
# LOAD TCS SCHEDULE
# --------------------------------------------------

def load_schedule():

    data = load_json(SCHEDULE_FILE)

    if isinstance(data, dict):
        sections = data.get("sections", [])

    elif isinstance(data, list):
        sections = data

    else:
        raise ValueError(
            "Unexpected TCS schedule JSON structure."
        )

    if not sections:
        raise ValueError(
            "No schedule sections found. "
            "Run TCS validation first."
        )

    return sections


# --------------------------------------------------
# EXTRACT MAIN ALIGNMENT CHAINAGES
# --------------------------------------------------

def extract_main_alignment_chainages(pages):
    """
    Extract textual chainages from main alignment pages 2-60.

    Service-road pages are excluded from this first-pass check.
    """

    chainages = {}
    inspected_pages = 0

    for page in pages:

        page_number = page.get("page_number")

        try:
            page_number = int(page_number)
        except (ValueError, TypeError):
            continue

        if not MAIN_PAGE_START <= page_number <= MAIN_PAGE_END:
            continue

        inspected_pages += 1

        text = page.get("text", "")

        if not isinstance(text, str):
            continue

        for match in CHAINAGE_PATTERN.finditer(text):

            normalized = (
                f"{match.group(1)}+{match.group(2)}"
            )

            try:
                metres = chainage_to_metres(normalized)
            except ValueError:
                continue

            evidence = {
                "page_number": page_number,
                "matched_chainage": normalized,
                "context": text[
                    max(0, match.start() - 50):
                    min(len(text), match.end() + 50)
                ].replace("\n", " ").strip()
            }

            chainages.setdefault(metres, []).append(evidence)

    return chainages, inspected_pages


# --------------------------------------------------
# GRID-AWARE ENDPOINT CLASSIFICATION
# --------------------------------------------------

LABEL_TOLERANCE_M = 1.0     # label within 1 m = same station
GRID_MAX_GAP_M = 20.0       # labels printed every 20 m on the sheets


def classify_endpoint(target, plan_chainages, sorted_keys):
    """
    Classify a schedule chainage against extracted sheet labels.

    EXACT              - the same number is printed on a sheet
    NEAR_LABEL         - a label within LABEL_TOLERANCE_M is printed
    BETWEEN_LABELS     - labels are printed on both sides, no more than
                         GRID_MAX_GAP_M away, on the same sheet. The
                         chainage lies on the printed grid, so a missing
                         exact label is expected and is not a finding.
    None               - none of the above: needs verification.
    """

    if target in plan_chainages:
        return "EXACT", plan_chainages[target]

    lower = [k for k in sorted_keys if k < target][-1:]
    upper = [k for k in sorted_keys if k > target][:1]

    for key in lower + upper:
        if abs(key - target) <= LABEL_TOLERANCE_M:
            return "NEAR_LABEL", plan_chainages[key]

    if lower and upper:

        low, high = lower[0], upper[0]

        if (
            target - low <= GRID_MAX_GAP_M
            and high - target <= GRID_MAX_GAP_M
        ):

            low_pages = {
                e["page_number"] for e in plan_chainages[low]
            }
            high_pages = {
                e["page_number"] for e in plan_chainages[high]
            }

            if low_pages & high_pages:
                return (
                    "BETWEEN_LABELS",
                    plan_chainages[low] + plan_chainages[high]
                )

    return None, []


# --------------------------------------------------
# VALIDATE SCHEDULE ENDPOINTS
# --------------------------------------------------

def validate_endpoints(sections, plan_chainages):

    findings = []
    checked_points = 0
    matched_points = 0
    outcome_counts = {"EXACT": 0, "NEAR_LABEL": 0, "BETWEEN_LABELS": 0}
    sorted_keys = sorted(plan_chainages)

    for section in sections:

        for endpoint_type in ("from", "to"):

            value = section.get(endpoint_type)

            if not value:
                continue

            checked_points += 1

            try:
                target = chainage_to_metres(value)

            except ValueError as error:

                raise ValueError(
                    f"Invalid chainage in schedule section "
                    f"{section.get('serial')}: {error}"
                )

            outcome, evidence = classify_endpoint(
                target, plan_chainages, sorted_keys
            )

            if outcome:

                outcome_counts[outcome] += 1

                if outcome == "EXACT":
                    matched_points += 1

            else:

                findings.append({

                    "severity": "Requires verification",

                    "issue": (
                        f"Schedule section "
                        f"{section.get('serial')} "
                        f"{endpoint_type} chainage {value} "
                        "was not found in the inspected main "
                        "Plan & Profile text."
                    ),

                    "section_serial": section.get("serial"),

                    "schedule_page": section.get("page"),

                    "chainage": value,

                    "tcs": section.get("tcs"),

                    "source_document": PLAN_FILE.name,

                    "recommendation": (
                        "Inspect the corresponding original "
                        "Plan & Profile drawing. Text extraction "
                        "may omit or misread drawing labels."
                    )

                })

    return findings, checked_points, matched_points, outcome_counts


# --------------------------------------------------
# MAIN EXECUTION
# --------------------------------------------------

def main():

    print("\n" + "=" * 65)
    print("HIGHWAYGUARD AI - INTERMEDIATE CHAINAGE VALIDATION")
    print("=" * 65)

    try:

        # Load source data.
        pages = load_pages()
        sections = load_schedule()

        # Extract chainages from the main alignment.
        plan_chainages, inspected_pages = (
            extract_main_alignment_chainages(pages)
        )

        if not plan_chainages:
            raise ValueError(
                "No chainages extracted from the inspected "
                "main alignment pages."
            )

        # Compare schedule endpoints.
        findings, checked_points, matched_points, outcome_counts = (
            validate_endpoints(
                sections,
                plan_chainages
            )
        )

        # Prepare results.
        output = {

            "project": "NH-753B",

            "validation_type": (
                "Intermediate chainage text consistency"
            ),

            "schedule_sections": len(sections),

            "plan_profile_pages_inspected": len(pages),

            "main_alignment_page_range": (
                f"{MAIN_PAGE_START}-{MAIN_PAGE_END}"
            ),

            "main_alignment_pages_actually_inspected": (
                inspected_pages
            ),

            "unique_plan_chainages_detected": (
                len(plan_chainages)
            ),

            "schedule_endpoint_checks": checked_points,

            "text_matches": matched_points,

            "near_label_matches": outcome_counts["NEAR_LABEL"],

            "between_label_matches": outcome_counts["BETWEEN_LABELS"],

            "points_requiring_verification": len(findings),

            "findings": findings,

            "limitation": (
                "This first-pass check compares schedule section "
                "endpoints with extracted text from main alignment "
                "pages 2-60. Missing text matches are not confirmed "
                "engineering discrepancies. Drawing inspection is "
                "required. It does not validate geometry, curvature, "
                "coordinates, or design compliance."
            )

        }

        # Save results.
        OUTPUT_FILE.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        with open(
            OUTPUT_FILE,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                output,
                file,
                indent=4,
                ensure_ascii=False
            )

        # Display summary.
        print(f"\nSchedule sections: {len(sections)}")

        print(
            f"Plan & Profile pages in source: {len(pages)}"
        )

        print(
            f"Main alignment pages inspected: {inspected_pages}"
        )

        print(
            f"Unique Plan & Profile chainages: "
            f"{len(plan_chainages)}"
        )

        print(
            f"Schedule endpoint checks: {checked_points}"
        )

        print(
            f"Exact text matches: {matched_points}"
        )

        print(
            f"Within 1 m of a printed label: "
            f"{outcome_counts['NEAR_LABEL']}"
        )

        print(
            f"Between printed labels (20 m grid): "
            f"{outcome_counts['BETWEEN_LABELS']}"
        )

        print(
            f"Points requiring verification: {len(findings)}"
        )

        print(f"\nResults saved to: {OUTPUT_FILE}")

        print("=" * 65)
        print("INTERMEDIATE CHAINAGE VALIDATION COMPLETED")
        print("=" * 65)

    except Exception as error:

        print(f"\nCHAINAGE VALIDATION FAILED: {error}")

        raise SystemExit(1)


if __name__ == "__main__":
    main()
