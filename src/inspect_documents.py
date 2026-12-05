
from pathlib import Path
import json

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data" / "processed"

print("\nHIGHWAYGUARD AI - DOCUMENT INSPECTOR")
print("=" * 65)

# 1. Inspect pages with little or no extracted text
print("\n1. PAGES REQUIRING MANUAL INSPECTION")

for file_path in DATA_DIR.glob("*.json"):
    with open(file_path, "r", encoding="utf-8") as file:
        data = json.load(file)

    for page in data["pages"]:
        if page["needs_ocr"]:
            print(f"\nDocument: {data['filename']}")
            print(f"Page: {page['page_number']}")
            print(f"Characters: {page['character_count']}")
            print("Extracted text:")
            print(page["text"][:300] or "[NO TEXT EXTRACTED]")

# 2. Inspect TCS Schedule
print("\n\n2. TCS SCHEDULE PAGE CONTENT")
print("=" * 65)

for file_path in DATA_DIR.glob("*.json"):
    if file_path.stem == "TCS Schedule NH-753B (02-09-2026)":
        with open(file_path, "r", encoding="utf-8") as file:
            data = json.load(file)

        for page in data["pages"]:
            print(f"\n--- PAGE {page['page_number']} ---")
            print(page["text"][:3000])

        break
else:
    print("TCS Schedule JSON not found.")

print("\nINSPECTION COMPLETED")
