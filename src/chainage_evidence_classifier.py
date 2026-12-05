
import json
from pathlib import Path

INPUT_FILE = Path(
    "outputs/observations/chainage_context_evidence.json"
)

OUTPUT_FILE = Path(
    "outputs/observations/chainage_classification.json"
)


def classify(item):
    candidates = item["nearby_labels_within_20m"]

    if not candidates:
        return "MANUAL_REVIEW"

    distances = [
        candidate["distance_metres"]
        for candidate in candidates
    ]

    if any(distance == 0 for distance in distances):
        return "EXACT_MATCH"

    if min(distances) < 1:
        return "NEAR_IDENTICAL_LABEL"

    # Check whether labels occur on both sides of the
    # schedule chainage on the same PDF page.
    target = item["schedule_chainage"]

    def metres(value):
        km, m = value.split("+")
        return int(km) * 1000 + float(m)

    target_value = metres(target)

    page_groups = {}

    for candidate in candidates:
        page_groups.setdefault(candidate["page"], []).append(
            metres(candidate["chainage"])
        )

    for values in page_groups.values():
        if any(v < target_value for v in values) and any(
            v > target_value for v in values
        ):
            return "BETWEEN_STATION_LABELS"

    if min(distances) <= 20:
        return "NEARBY_REFERENCE_REQUIRES_REVIEW"

    return "MANUAL_REVIEW"


def main():
    with open(INPUT_FILE, encoding="utf-8") as file:
        data = json.load(file)

    results = []

    for item in data["results"]:
        classification = classify(item)

        results.append({
            "schedule_chainage": item["schedule_chainage"],
            "classification": classification,
            "nearby_evidence": item["nearby_labels_within_20m"]
        })

    summary = {}

    for item in results:
        key = item["classification"]
        summary[key] = summary.get(key, 0) + 1

    output = {
        "project": "NH-753B",
        "validation_type": "Chainage evidence classification",
        "total_unique_chainages": len(results),
        "classification_summary": summary,
        "results": results,
        "limitation": (
            "Automated classification is based on extracted text "
            "and numerical proximity. It does not establish "
            "engineering compliance or replace drawing review."
        )
    }

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
        json.dump(output, file, indent=4)

    print("=" * 65)
    print("HIGHWAYGUARD AI - CHAINAGE EVIDENCE CLASSIFICATION")
    print("=" * 65)

    for category, count in summary.items():
        print(f"{category}: {count}")

    print("\nUnique chainages classified:", len(results))
    print("Results saved to:", OUTPUT_FILE)
    print("CLASSIFICATION COMPLETED")


if __name__ == "__main__":
    main()
