
import json
import re
import sys

from pathlib import Path


# --------------------------------------------------
# PROJECT PATHS
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

FINDINGS_FILE = (
    BASE_DIR
    / "outputs"
    / "observations"
    / "plan_profile_findings.json"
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
    / "unmatched_chainage_investigation.json"
)


# --------------------------------------------------
# CHAINAGE PATTERN
# --------------------------------------------------

PATTERN = re.compile(
    r"(?<!\d)(\d{1,3})\s*\+\s*"
    r"(\d{1,3}(?:\.\d+)?)(?!\d)"
)


# --------------------------------------------------
# JSON LOADER
# --------------------------------------------------

def load_json(path):

    if not path.exists():
        raise FileNotFoundError(
            f"Required file not found: {path}"
        )

    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


# --------------------------------------------------
# CHAINAGE CONVERSION
# --------------------------------------------------

def to_metres(value):

    match = re.fullmatch(
        r"\s*(\d{1,3})\s*\+\s*"
        r"(\d{1,3}(?:\.\d+)?)\s*",
        str(value)
    )

    if not match:
        raise ValueError(
            f"Invalid chainage format: {value}"
        )

    km = int(match.group(1))
    metres = float(match.group(2))

    return km * 1000 + metres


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

    if not pages:
        raise ValueError(
            "No Plan & Profile pages found."
        )

    return pages


# --------------------------------------------------
# FIND CHAINAGE MATCHES
# --------------------------------------------------

def find_matches(target, pages):

    matches = []

    for page in pages:

        page_number = page.get("page_number", "Unknown")
        text = page.get("text", "")

        if not isinstance(text, str):
            continue

        for match in PATTERN.finditer(text):

            candidate = (
                f"{match.group(1)}+{match.group(2)}"
            )

            try:
                candidate_metres = to_metres(candidate)

            except ValueError:
                continue

            if abs(candidate_metres - target) < 0.001:

                matches.append({

                    "page": page_number,

                    "chainage": candidate,

                    "alignment_group": (
                        "Main alignment"
                        if isinstance(page_number, int)
                        and 2 <= page_number <= 60
                        else "Other / additional pages"
                    ),

                    "context": text[
                        max(0, match.start() - 60):
                        min(len(text), match.end() + 60)
                    ].replace("\n", " ").strip()

                })

    return matches


# --------------------------------------------------
# CLASSIFY INVESTIGATION RESULT
# --------------------------------------------------

def classify_matches(matches):

    main_matches = [
        item for item in matches
        if item["alignment_group"] == "Main alignment"
    ]

    additional_matches = [
        item for item in matches
        if item["alignment_group"] == "Other / additional pages"
    ]

    if main_matches:

        return "FOUND_ON_MAIN_ALIGNMENT_PAGE"

    if additional_matches:

        return "FOUND_ON_OTHER_OR_ADDITIONAL_PAGE"

    return "NOT_FOUND_IN_ANY_EXTRACTED_PAGE"


# --------------------------------------------------
# MAIN INVESTIGATION
# --------------------------------------------------

def main():

    print("\n" + "=" * 65)
    print("HIGHWAYGUARD AI - UNMATCHED CHAINAGE INVESTIGATION")
    print("=" * 65)

    try:

        findings_data = load_json(FINDINGS_FILE)
        pages = load_pages()

        findings = findings_data.get("findings", [])

        if not findings:
            print(
                "\nNo unmatched chainage findings to investigate."
            )
            OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
                json.dump({
                    "project": "NH-753B",
                    "investigation": (
                        "Unmatched chainages across all extracted pages"
                    ),
                    "findings_investigated": 0,
                    "main_alignment_matches": 0,
                    "additional_page_matches": 0,
                    "not_found_in_any_extracted_page": 0,
                    "results": [],
                    "limitation": "No unmatched chainages to investigate."
                }, file, indent=4)
            return

        results = []

        for finding in findings:

            chainage = finding.get("chainage")

            if not chainage:
                continue

            target = to_metres(chainage)

            matches = find_matches(
                target,
                pages
            )

            status = classify_matches(matches)

            results.append({

                "section_serial": finding.get("section_serial"),

                "schedule_chainage": chainage,

                "tcs": finding.get("tcs"),

                "matches_across_all_pages": matches,

                "status": status

            })

        # --------------------------------------------------
        # SUMMARY
        # --------------------------------------------------

        main_count = sum(
            item["status"] == "FOUND_ON_MAIN_ALIGNMENT_PAGE"
            for item in results
        )

        additional_count = sum(
            item["status"] == "FOUND_ON_OTHER_OR_ADDITIONAL_PAGE"
            for item in results
        )

        not_found_count = sum(
            item["status"] == "NOT_FOUND_IN_ANY_EXTRACTED_PAGE"
            for item in results
        )

        output = {

            "project": "NH-753B",

            "investigation": (
                "Unmatched chainages across all extracted pages"
            ),

            "findings_investigated": len(results),

            "main_alignment_matches": main_count,

            "additional_page_matches": additional_count,

            "not_found_in_any_extracted_page": not_found_count,

            "results": results,

            "limitation": (
                "This investigation searches extracted PDF text "
                "for exact numerical chainage matches. A missing "
                "match does not prove that a chainage is absent "
                "from the original drawing. Visual inspection or "
                "OCR may be required."
            )

        }

        # --------------------------------------------------
        # SAVE OUTPUT
        # --------------------------------------------------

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

        # --------------------------------------------------
        # DISPLAY RESULTS
        # --------------------------------------------------

        print(
            f"\nFindings investigated: {len(results)}"
        )

        print(
            f"Found on main alignment pages: {main_count}"
        )

        print(
            f"Found on additional pages: {additional_count}"
        )

        print(
            f"Not found in extracted pages: {not_found_count}"
        )

        print("\nIndividual investigation results:")

        for item in results:

            print(
                f"Section {item['section_serial']} | "
                f"{item['schedule_chainage']} | "
                f"{item['status']} | "
                f"Matches: "
                f"{len(item['matches_across_all_pages'])}"
            )

        print("\n" + "-" * 65)

        print(
            f"Results saved to: {OUTPUT_FILE}"
        )

        print(
            "UNMATCHED CHAINAGE INVESTIGATION COMPLETED"
        )

    except Exception as error:

        print(
            f"\nINVESTIGATION FAILED: {error}"
        )

        raise SystemExit(1)


if __name__ == "__main__":
    main()
