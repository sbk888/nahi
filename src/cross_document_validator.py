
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
    / "data"
    / "processed"
    / "TCS Schedule NH-753B (02-09-2026).json"
)

DRAWING_FILE = (
    BASE_DIR
    / "outputs"
    / "observations"
    / "drawing_references.json"
)

OUTPUT_FILE = (
    BASE_DIR
    / "outputs"
    / "observations"
    / "cross_document_findings.json"
)


# --------------------------------------------------
# TCS REFERENCE NORMALIZATION
# --------------------------------------------------

def normalize_tcs(value):
    """Normalize TCS references for comparison."""

    if not isinstance(value, str):
        raise ValueError(f"Invalid TCS reference: {value}")

    value = value.upper()
    value = re.sub(r"\s+", "", value)
    value = value.replace("(", "").replace(")", "")

    return value


# --------------------------------------------------
# JSON LOADING
# --------------------------------------------------

def load_json(path):
    """Load JSON and report missing or invalid files."""

    if not path.exists():
        raise FileNotFoundError(
            f"Required file not found: {path}"
        )

    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


# --------------------------------------------------
# SCHEDULE EXTRACTION
# --------------------------------------------------

def extract_schedule_sections(document):
    """Extract TCS sections while preserving source pages."""

    if isinstance(document, dict):
        pages = document.get("pages", [])

    elif isinstance(document, list):
        pages = document

    else:
        raise ValueError("Unexpected schedule JSON structure.")

    if not isinstance(pages, list) or not pages:
        raise ValueError("No schedule pages found.")

    sections = []

    pattern = re.compile(
        r"(?m)^\s*(\d{1,3})\s*\n"
        r"\s*(\d{1,3}\+\d{3})\s*\n"
        r"\s*(\d{1,3}\+\d{3})\s*\n"
        r"\s*(\d{1,6})\s*\n"
        r"\s*(TCS-[A-Z0-9]+)\s*\n"
        r"(.*?)(?=^\s*\d{1,3}\s*\n"
        r"\s*\d{1,3}\+\d{3}\s*\n|\Z)",
        re.DOTALL
    )

    for page in pages:

        if not isinstance(page, dict):
            continue

        page_number = page.get("page_number", "Unknown")
        page_text = page.get("text", "")

        if not isinstance(page_text, str):
            continue

        for match in pattern.finditer(page_text):

            sections.append({
                "serial_number": int(match.group(1)),
                "from_chainage": match.group(2),
                "to_chainage": match.group(3),
                "reported_length": int(match.group(4)),
                "tcs_reference": normalize_tcs(match.group(5)),
                "description": " ".join(
                    match.group(6).split()
                ),
                "schedule_page": page_number
            })

    return sections


# --------------------------------------------------
# DRAWING REFERENCE LOADING
# --------------------------------------------------

def build_drawing_lookup(document):
    """Build a normalized TCS-to-drawing-page lookup."""

    if not isinstance(document, dict):
        raise ValueError("Unexpected drawing JSON structure.")

    references = document.get("references")

    if not isinstance(references, list):
        raise ValueError("Drawing references list is missing.")

    drawing_lookup = {}

    for item in references:

        if not isinstance(item, dict):
            continue

        reference_value = item.get("tcs_reference")

        if not reference_value:
            continue

        reference = normalize_tcs(reference_value)

        pages = item.get("pages", [])

        if reference not in drawing_lookup:
            drawing_lookup[reference] = []

        # Preserve all page references without duplicates.
        for page in pages:

            if page not in drawing_lookup[reference]:
                drawing_lookup[reference].append(page)

    return drawing_lookup


# --------------------------------------------------
# CROSS-DOCUMENT VALIDATION
# --------------------------------------------------

def validate_cross_document(schedule_sections, drawing_lookup):

    findings = []

    used_references = set()

    for section in schedule_sections:

        schedule_ref = section["tcs_reference"]

        used_references.add(schedule_ref)

        if schedule_ref not in drawing_lookup:

            findings.append({

                "finding_id": (
                    f"CDV-{section['serial_number']:03d}"
                ),

                # This is an extraction-level review item,
                # not a confirmed engineering defect.
                "severity": "Advisory",

                "status": "Requires verification",

                "issue": (
                    "Schedule TCS reference not found "
                    "in extracted drawing references"
                ),

                "tcs_reference": schedule_ref,

                "serial_number": section["serial_number"],

                "schedule_page": section["schedule_page"],

                "drawing_pages": [],

                "evidence": {

                    "schedule_chainage": (
                        section["from_chainage"]
                        + " to "
                        + section["to_chainage"]
                    ),

                    "description": section["description"]

                },

                "recommendation": (
                    "Inspect the original drawing PDF and "
                    "verify whether the corresponding "
                    "cross-section reference is present."
                )

            })

    # Identify drawing references not used in the schedule.
    unused_references = []

    for reference, pages in drawing_lookup.items():

        if reference not in used_references:

            unused_references.append({

                "tcs_reference": reference,

                "drawing_pages": pages,

                "status": (
                    "Not referenced in extracted schedule"
                )

            })

    return findings, unused_references, used_references


# --------------------------------------------------
# MAIN EXECUTION
# --------------------------------------------------

def main():

    print("\n" + "=" * 65)
    print("HIGHWAYGUARD AI - CROSS-DOCUMENT VALIDATION")
    print("=" * 65)

    try:

        # Load source documents.
        schedule_document = load_json(SCHEDULE_FILE)
        drawing_document = load_json(DRAWING_FILE)

        # Extract schedule sections.
        schedule_sections = extract_schedule_sections(
            schedule_document
        )

        if not schedule_sections:
            raise ValueError(
                "No TCS schedule sections extracted. "
                "Check the source PDF extraction."
            )

        # Build drawing reference lookup.
        drawing_lookup = build_drawing_lookup(
            drawing_document
        )

        # Perform matching.
        findings, unused_references, used_references = (
            validate_cross_document(
                schedule_sections,
                drawing_lookup
            )
        )

        matched_sections = (
            len(schedule_sections) - len(findings)
        )

        # Prepare structured result.
        result = {

            "project": "NH-753B",

            "validation_type": (
                "Schedule-to-drawing reference validation"
            ),

            "schedule_sections_extracted": len(schedule_sections),

            "unique_schedule_references": len(used_references),

            "unique_drawing_references": len(drawing_lookup),

            "matched_schedule_sections": matched_sections,

            "unmatched_schedule_sections": len(findings),

            "findings": findings,

            "drawing_references_not_used_in_schedule": (
                unused_references
            ),

            "validation_note": (
                "Reference matching checks extracted text only. "
                "A missing extracted reference is not proof that "
                "a drawing is absent. Original PDF verification "
                "is required."
            )

        }

        # Save validation results.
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
                result,
                file,
                indent=4,
                ensure_ascii=False
            )

        # Display summary.
        print(
            f"Schedule sections extracted: "
            f"{len(schedule_sections)}"
        )

        print(
            f"Drawing references: "
            f"{len(drawing_lookup)}"
        )

        print(
            f"Matched sections: {matched_sections}"
        )

        print(
            f"Unmatched sections: {len(findings)}"
        )

        print(
            f"Unused drawing references: "
            f"{len(unused_references)}"
        )

        print("-" * 65)

        if findings:

            print("REFERENCES REQUIRING VERIFICATION:")

            for finding in findings:

                print(
                    f"{finding['tcs_reference']} | "
                    f"Schedule page: {finding['schedule_page']} | "
                    f"Section: {finding['serial_number']}"
                )

        else:

            print(
                "No unmatched schedule references detected."
            )

        print("-" * 65)

        print(f"Results saved to: {OUTPUT_FILE}")

        print("CROSS-DOCUMENT VALIDATION COMPLETED")

    except Exception as error:

        print(f"\nCROSS-DOCUMENT VALIDATION FAILED: {error}")

        raise SystemExit(1)


if __name__ == "__main__":
    main()
