
import json
import re
from pathlib import Path

INPUT_FILE = Path(
    "data/processed/NH 753B - Plan & Profile.json"
)

PATTERN = re.compile(
    r"(?<!\d)(\d{1,3})\s*\+\s*(\d{1,3}(?:\.\d+)?)(?!\d)"
)

TARGET_START = 116670
TARGET_END = 172900


def to_metres(value):
    km, metres = value.split("+")
    return int(km) * 1000 + float(metres)


def main():
    with open(INPUT_FILE, "r", encoding="utf-8") as file:
        document = json.load(file)

    pages = (
        document.get("pages", [])
        if isinstance(document, dict)
        else document
    )

    all_values = []

    print("=" * 65)
    print("HIGHWAYGUARD AI - PLAN & PROFILE ENDPOINT INSPECTION")
    print("=" * 65)

    for page in pages:
        page_number = page.get("page_number", "Unknown")
        text = page.get("text", "")

        matches = PATTERN.findall(text)

        values = [
            f"{km}+{metres}"
            for km, metres in matches
        ]

        if not values:
            continue

        all_values.extend(
            (to_metres(value), value, page_number)
            for value in values
        )

        print(f"\nPDF PAGE {page_number}")
        print("First candidates:", values[:5])
        print("Last candidates:", values[-5:])

    print("\n" + "=" * 65)
    print("ENDPOINT INVESTIGATION")
    print("=" * 65)

    near_start = [
        item for item in all_values
        if abs(item[0] - TARGET_START) <= 1000
    ]

    near_end = [
        item for item in all_values
        if abs(item[0] - TARGET_END) <= 1000
    ]

    print("\nCandidates near schedule START (116+670):")

    for metres, value, page in near_start[:30]:
        print(f"{value} | PDF page {page}")

    print("\nCandidates near schedule END (172+900):")

    for metres, value, page in near_end[:30]:
        print(f"{value} | PDF page {page}")

    print("\n" + "=" * 65)
    print(f"Total candidates: {len(all_values)}")
    print("ENDPOINT INSPECTION COMPLETED")


if __name__ == "__main__":
    main()
