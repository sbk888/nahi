
import json
from pathlib import Path

FINDINGS_FILE = Path(
    "outputs/observations/plan_profile_findings.json"
)

INVESTIGATION_FILE = Path(
    "outputs/observations/unmatched_chainage_investigation.json"
)

PLAN_FILE = Path(
    "data/processed/NH 753B - Plan & Profile.json"
)

OUTPUT_FILE = Path(
    "outputs/observations/nearest_chainage_analysis.json"
)


def to_metres(value):
    km, metres = value.replace(" ", "").split("+")
    return int(km) * 1000 + float(metres)


def main():
    findings = json.load(open(FINDINGS_FILE, encoding="utf-8"))
    document = json.load(open(PLAN_FILE, encoding="utf-8"))

    pages = document.get("pages", []) if isinstance(document, dict) else document

    # Collect chainages from main alignment pages only.
    plan_points = []

    for page in pages:
        page_number = page.get("page_number", 0)

        if not 2 <= page_number <= 60:
            continue

        # Reuse the chainages already extracted by the investigation.
        # The investigation file contains matches, not all plan points.
        # Therefore this analyzer uses the original text extraction regex.
        import re
        pattern = re.compile(
            r"(?<!\d)(\d{1,3})\s*\+\s*(\d{1,3}(?:\.\d+)?)(?!\d)"
        )

        for match in pattern.finditer(page.get("text", "")):
            value = match.group(0).replace(" ", "")

            try:
                plan_points.append({
                    "metres": to_metres(value),
                    "chainage": value,
                    "page": page_number
                })
            except ValueError:
                pass

    # Deduplicate identical chainage/page combinations.
    unique = {}
    for point in plan_points:
        key = (point["metres"], point["page"])
        unique[key] = point

    plan_points = list(unique.values())

    # Deduplicate unmatched schedule chainages.
    unmatched = sorted({
        item["chainage"]
        for item in findings["findings"]
    })

    results = []

    for chainage in unmatched:
        target = to_metres(chainage)

        nearest = sorted(
            plan_points,
            key=lambda point: abs(point["metres"] - target)
        )[:5]

        results.append({
            "schedule_chainage": chainage,
            "nearest_plan_profile_points": [
                {
                    "chainage": point["chainage"],
                    "page": point["page"],
                    "distance_metres": round(
                        abs(point["metres"] - target), 2
                    )
                }
                for point in nearest
            ]
        })

    output = {
        "analysis": "Nearest extracted Plan & Profile chainages",
        "unique_unmatched_chainages": len(unmatched),
        "plan_points_compared": len(plan_points),
        "results": results,
        "limitation": (
            "Nearest textual chainages are investigative clues, "
            "not proof of alignment consistency or discrepancy."
        )
    }

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
        json.dump(output, file, indent=4)

    print("=" * 65)
    print("HIGHWAYGUARD AI - NEAREST CHAINAGE ANALYSIS")
    print("=" * 65)
    print("Unique unmatched chainages:", len(unmatched))
    print("Plan chainage points compared:", len(plan_points))

    for item in results[:10]:
        print("\nSchedule:", item["schedule_chainage"])
        for point in item["nearest_plan_profile_points"]:
            print(
                "  Nearby:", point["chainage"],
                "| Page:", point["page"],
                "| Difference:", point["distance_metres"], "m"
            )

    print("\nSaved to:", OUTPUT_FILE)
    print("NEAREST CHAINAGE ANALYSIS COMPLETED")


if __name__ == "__main__":
    main()
