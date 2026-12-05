
import json
from pathlib import Path

file_path = Path(
    "data/processed/NH 753B TCS -02-09-2026.json"
)

if not file_path.exists():
    print("ERROR: TCS drawing JSON not found.")
    print("Check the filename inside data/processed/")
else:
    with open(file_path, "r", encoding="utf-8") as file:
        data = json.load(file)

    pages = data.get("pages", [])

    print("=" * 55)
    print("HIGHWAYGUARD AI - TCS DRAWING INSPECTION")
    print("=" * 55)

    for page in pages:
        page_number = page.get("page_number", "?")
        page_text = page.get("text", "")

        print(f"\n--- PAGE {page_number} ---")
        print(page_text[:2500])

    print("\nDRAWING INSPECTION COMPLETED")
