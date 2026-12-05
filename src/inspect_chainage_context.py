
import json
import re
from pathlib import Path

PLAN_FILE = Path("data/processed/NH 753B - Plan & Profile.json")
FINDINGS_FILE = Path("outputs/observations/plan_profile_findings.json")
OUTPUT_FILE = Path("outputs/observations/chainage_context_evidence.json")

PATTERN = re.compile(
    r"(?<!\d)(\d{1,3})\s*\+\s*(\d{1,3}(?:\.\d+)?)(?!\d)"
)


def to_metres(value):
    km, metres = value.replace(" ", "").split("+")
    return int(km) * 1000 + float(metres)


def main():
    with open(PLAN_FILE, encoding="utf-8") as f:
        document = json.load(f)

    with open(FINDINGS_FILE, encoding="utf-8") as f:
        findings = json.load(f)

    pages = document.get("pages", []) if isinstance(document, dict) else document

    targets = sorted({
        item["chainage"] for item in findings["findings"]
    }, key=to_metres)

    results = []

    for target in targets:
        target_metres = to_metres(target)
        candidates = []

        for page in pages:
            page_number = page.get("page_number", 0)

            if not 2 <= page_number <= 60:
                continue

            text = page.get("text", "")

            for match in PATTERN.finditer(text):
                candidate = match.group(0).replace(" ", "")
                distance = abs(to_metres(candidate) - target_metres)

                if distance <= 20:
                    start = max(0, match.start() - 100)
                    end = min(len(text), match.end() + 100)

                    candidates.append({
                        "chainage": candidate,
                        "page": page_number,
                        "distance_metres": round(distance, 2),
                        "context": text[start:end].replace("\n", " ")
                    })

        candidates.sort(key=lambda x: x["distance_metres"])

        results.append({
            "schedule_chainage": target,
            "nearby_labels_within_20m": candidates
        })

    output = {
        "analysis": "Chainage context evidence inspection",
        "unique_schedule_chainages": len(targets),
        "results": results,
        "limitation": (
            "Nearby textual labels are candidates for manual review. "
            "They do not establish engineering compliance."
        )
    }

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=4)

    print("=" * 65)
    print("HIGHWAYGUARD AI - CHAINAGE CONTEXT INSPECTION")
    print("=" * 65)

    for item in results[:10]:
        print("\nSchedule:", item["schedule_chainage"])

        for candidate in item["nearby_labels_within_20m"][:3]:
            print(
                "  Label:", candidate["chainage"],
                "| Page:", candidate["page"],
                "| Difference:", candidate["distance_metres"], "m"
            )
            print("  Context:", candidate["context"][:180])

    print("\nUnique chainages inspected:", len(results))
    print("Saved to:", OUTPUT_FILE)


if __name__ == "__main__":
    main()
