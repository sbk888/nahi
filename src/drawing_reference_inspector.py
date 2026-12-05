
import json
import re
import sys

from pathlib import Path
from collections import defaultdict


# --------------------------------------------------
# PROJECT DIRECTORIES
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

INPUT_FILE = (
    BASE_DIR
    / "data"
    / "processed"
    / "NH 753B TCS -02-09-2026.json"
)

OUTPUT_FILE = (
    BASE_DIR
    / "outputs"
    / "observations"
    / "drawing_references.json"
)


# --------------------------------------------------
# TCS REFERENCE PATTERN
# --------------------------------------------------

# Supports:
# TCS-1
# TCS-10
# TCS-11(A)
# TCS-11 (B)
# TCS-11A

TCS_PATTERN = re.compile(
    r"\bTCS\s*-\s*(\d{1,2})\s*"
    r"(?:\(\s*([A-Z])\s*\)|([A-Z])\b)?",
    re.IGNORECASE
)


# --------------------------------------------------
# REFERENCE NORMALIZATION
# --------------------------------------------------

def normalize_tcs(match):

    number = match.group(1)

    suffix = (
        match.group(2)
        or match.group(3)
        or ""
    )

    return f"TCS-{number}{suffix.upper()}"


# --------------------------------------------------
# PAGE SORTING
# --------------------------------------------------

def page_sort_key(value):

    try:
        return (0, int(value))
    except (ValueError, TypeError):
        return (1, str(value))


# --------------------------------------------------
# DRAWING REFERENCE EXTRACTION
# --------------------------------------------------

def extract_references(pages):

    references = defaultdict(list)
    suspicious_lines = []

    for page in pages:

        page_number = page.get("page_number", "Unknown")
        page_text = page.get("text", "")

        if not isinstance(page_text, str):
            continue

        for line in page_text.splitlines():

            cleaned_line = line.strip()

            if not cleaned_line:
                continue

            matches = list(
                TCS_PATTERN.finditer(cleaned_line)
            )

            for match in matches:

                reference = normalize_tcs(match)

                evidence = {
                    "page_number": page_number,
                    "raw_line": cleaned_line
                }

                if evidence not in references[reference]:

                    references[reference].append(evidence)

                # Long lines are flagged for manual inspection.
                # Length alone does not establish an error.
                if len(cleaned_line) > 60:

                    suspicious_item = {
                        "page_number": page_number,
                        "reference": reference,
                        "raw_line": cleaned_line
                    }

                    if suspicious_item not in suspicious_lines:
                        suspicious_lines.append(suspicious_item)

    return references, suspicious_lines


# --------------------------------------------------
# OUTPUT GENERATION
# --------------------------------------------------

def build_results(references, suspicious_lines, pages):

    results = []

    def reference_sort_key(item):

        match = re.search(r"\d+", item)

        number = int(match.group()) if match else 0

        suffix = re.sub(r"^TCS-\d+", "", item)

        return number, suffix

    for reference in sorted(
        references,
        key=reference_sort_key
    ):

        evidence = references[reference]

        page_numbers = sorted(
            {item["page_number"] for item in evidence},
            key=page_sort_key
        )

        results.append({
            "tcs_reference": reference,
            "pages": page_numbers,
            "evidence": evidence
        })

    return {
        "source_document": INPUT_FILE.name,
        "pages_inspected": len(pages),
        "total_unique_references": len(results),
        "references": results,
        "manual_review_lines": suspicious_lines
    }


# --------------------------------------------------
# MAIN EXECUTION
# --------------------------------------------------

def main():

    print("\n" + "=" * 60)
    print("HIGHWAYGUARD AI - DRAWING REFERENCE INSPECTION")
    print("=" * 60)

    if not INPUT_FILE.exists():

        print(f"ERROR: Input file not found: {INPUT_FILE}")
        raise SystemExit(1)

    try:

        with open(
            INPUT_FILE,
            "r",
            encoding="utf-8"
        ) as file:

            document = json.load(file)

        # Support both dictionary and list JSON formats.
        if isinstance(document, dict):

            pages = document.get("pages", [])

        elif isinstance(document, list):

            pages = document

        else:

            raise ValueError("Unexpected JSON structure.")

        if not isinstance(pages, list) or not pages:

            raise ValueError("No valid pages found in input JSON.")

        references, suspicious_lines = extract_references(pages)

        results = build_results(
            references,
            suspicious_lines,
            pages
        )

        # Display detected references.
        for item in results["references"]:

            print(
                f"{item['tcs_reference']}: PDF pages "
                f"{', '.join(map(str, item['pages']))}"
            )

        # Save output.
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
                results,
                file,
                indent=4,
                ensure_ascii=False
            )

        print("-" * 60)
        print(f"Pages inspected: {results['pages_inspected']}")
        print(
            f"Unique references detected: "
            f"{results['total_unique_references']}"
        )
        print(
            f"Manual review lines: "
            f"{len(suspicious_lines)}"
        )
        print(f"Saved to: {OUTPUT_FILE}")
        print("DRAWING REFERENCE INSPECTION COMPLETED")

    except Exception as error:

        print(f"\nDRAWING INSPECTION FAILED: {error}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
