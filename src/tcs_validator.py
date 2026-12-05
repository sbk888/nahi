
from pathlib import Path
import json
import re
import csv
import sys

# --------------------------------------------------
# PROJECT DIRECTORIES
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data" / "processed"
OUTPUT_DIR = BASE_DIR / "outputs" / "observations"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

SOURCE_FILE = "TCS Schedule NH-753B (02-09-2026).json"


# --------------------------------------------------
# CHAINAGE CONVERSION
# --------------------------------------------------

def chainage_to_metres(value):
    """Convert chainage such as 116+670 into metres."""

    match = re.fullmatch(r"(\d{1,3})\+(\d{3})", str(value).strip())

    if not match:
        raise ValueError(f"Invalid chainage format: {value}")

    km = int(match.group(1))
    metres = int(match.group(2))

    return km * 1000 + metres


# --------------------------------------------------
# TCS SECTION EXTRACTION
# --------------------------------------------------

def extract_sections(data):
    """Extract TCS schedule sections page by page."""

    sections = []

    if "pages" not in data:
        raise ValueError("Invalid extraction JSON: 'pages' field missing.")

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

    for page in data["pages"]:

        text = page.get("text", "")

        for match in pattern.finditer(text):

            sections.append({
                "serial": int(match.group(1)),
                "from": match.group(2),
                "to": match.group(3),
                "length": int(match.group(4)),
                "tcs": match.group(5),
                "description": " ".join(
                    match.group(6).split()
                ),
                "page": page.get("page_number", "Unknown")
            })

    return sections


# --------------------------------------------------
# TCS VALIDATION
# --------------------------------------------------

def validate_sections(sections):
    """Perform arithmetic, serial and continuity checks."""

    findings = []

    def add_finding(section, issue, details):

        findings.append({
            "serial": section["serial"],
            "page": section["page"],
            "from": section["from"],
            "to": section["to"],
            "tcs": section["tcs"],
            "issue": issue,
            "details": details
        })

    # Check individual section measurements
    for section in sections:

        start = chainage_to_metres(section["from"])
        end = chainage_to_metres(section["to"])

        calculated = end - start

        if calculated != section["length"]:

            add_finding(
                section,
                "LENGTH_MISMATCH",
                f"Reported: {section['length']} m; "
                f"Calculated: {calculated} m"
            )

        if end <= start:

            add_finding(
                section,
                "INVALID_CHAINAGE_ORDER",
                "Ending chainage must be greater than starting chainage."
            )

    # Check duplicate serial numbers
    serials = [section["serial"] for section in sections]

    if len(serials) != len(set(serials)):

        duplicates = sorted({
            serial for serial in serials
            if serials.count(serial) > 1
        })

        findings.append({
            "issue": "DUPLICATE_SERIAL_NUMBER",
            "details": f"Duplicate serial numbers: {duplicates}"
        })

    # Check missing serial numbers
    expected = set(range(1, max(serials, default=0) + 1))
    missing = sorted(expected - set(serials))

    if missing:

        findings.append({
            "issue": "MISSING_SERIAL_NUMBERS",
            "details": f"Missing serial numbers: {missing}"
        })

    # Check chainage continuity
    ordered = sorted(sections, key=lambda section: section["serial"])

    for previous, current in zip(ordered, ordered[1:]):

        previous_end = chainage_to_metres(previous["to"])
        current_start = chainage_to_metres(current["from"])

        if previous_end != current_start:

            add_finding(
                current,
                "CHAINAGE_DISCONTINUITY",
                f"Previous section ends at {previous['to']}; "
                f"next section starts at {current['from']}."
            )

    return findings


# --------------------------------------------------
# OUTPUT GENERATION
# --------------------------------------------------

def save_results(sections, findings):
    """Save extracted sections and validation findings."""

    sections_file = OUTPUT_DIR / "tcs_sections.json"
    findings_file = OUTPUT_DIR / "tcs_findings.json"
    csv_file = OUTPUT_DIR / "tcs_findings.csv"

    with open(sections_file, "w", encoding="utf-8") as file:
        json.dump(
            sections,
            file,
            indent=4,
            ensure_ascii=False
        )

    with open(findings_file, "w", encoding="utf-8") as file:
        json.dump(
            findings,
            file,
            indent=4,
            ensure_ascii=False
        )

    # Always generate CSV, including when no findings exist.
    csv_fields = [
        "serial",
        "page",
        "from",
        "to",
        "tcs",
        "issue",
        "details"
    ]

    with open(
        csv_file,
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=csv_fields,
            extrasaction="ignore"
        )

        writer.writeheader()
        writer.writerows(findings)

    print("\nOutput files generated:")
    print(f"Sections JSON: {sections_file}")
    print(f"Findings JSON: {findings_file}")
    print(f"Findings CSV: {csv_file}")


# --------------------------------------------------
# MAIN EXECUTION
# --------------------------------------------------

def main():

    source = DATA_DIR / SOURCE_FILE

    print("\nHIGHWAYGUARD AI - TCS VALIDATION")
    print("=" * 55)

    # Check source availability
    if not source.exists():

        print(f"ERROR: Source file not found: {source}")
        raise SystemExit(1)

    try:

        with open(source, "r", encoding="utf-8") as file:
            data = json.load(file)

        sections = extract_sections(data)

        if not sections:

            print(
                "ERROR: No TCS sections extracted. "
                "Check PDF extraction and text format."
            )

            raise SystemExit(1)

        findings = validate_sections(sections)

        # Display results
        print(f"Extracted sections: {len(sections)}")
        print(f"Validation findings: {len(findings)}")

        if findings:

            print("\nVALIDATION FINDINGS")
            print("-" * 55)

            for finding in findings:

                print(f"\nIssue: {finding['issue']}")
                print(f"Details: {finding['details']}")
                print(
                    f"Source page: "
                    f"{finding.get('page', 'N/A')}"
                )

        else:

            print(
                "\nNo discrepancies detected "
                "by the implemented TCS checks."
            )

        save_results(sections, findings)

        print("\n" + "=" * 55)
        print("TCS VALIDATION COMPLETED")
        print("=" * 55)

    except SystemExit:
        raise

    except Exception as error:

        print(f"\nTCS VALIDATION FAILED: {error}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
