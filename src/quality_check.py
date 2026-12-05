
from pathlib import Path
import json

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data" / "processed"

total_files = 0
total_pages = 0
empty_pages = 0
ocr_candidates = 0

print("\nHIGHWAYGUARD AI - EXTRACTION QUALITY CHECK")
print("=" * 55)

for file_path in DATA_DIR.glob("*.json"):

    with open(file_path, "r", encoding="utf-8") as file:
        data = json.load(file)

    total_files += 1

    print(f"\nDocument: {data['filename']}")
    print(f"Pages: {data['total_pages']}")

    for page in data["pages"]:
        total_pages += 1
        text = page["text"]

        if len(text.strip()) == 0:
            empty_pages += 1

        if page["needs_ocr"]:
            ocr_candidates += 1

    sample = next(
        (p["text"] for p in data["pages"] if p["text"].strip()),
        ""
    )

    print("Sample extracted text:")
    print(sample[:300] if sample else "No selectable text found")

print("\n" + "=" * 55)
print("QUALITY SUMMARY")
print("=" * 55)

print(f"Documents checked: {total_files}")
print(f"Total pages: {total_pages}")
print(f"Completely empty pages: {empty_pages}")
print(f"Pages flagged for OCR inspection: {ocr_candidates}")
print("=" * 55)
