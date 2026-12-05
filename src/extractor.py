
from pathlib import Path
import json
import hashlib
import pymupdf

# Project directories
BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"
UPLOADED_DIR = RAW_DIR / "uploaded"
OUTPUT_DIR = BASE_DIR / "data" / "processed"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def calculate_file_hash(pdf_path):
    """Generate SHA-256 hash to identify duplicate PDFs."""

    sha256 = hashlib.sha256()

    with open(pdf_path, "rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            sha256.update(chunk)

    return sha256.hexdigest()


def extract_pdf(pdf_path):
    """Extract text page by page from a PDF."""

    document = pymupdf.open(pdf_path)
    pages = []

    try:
        for page_number, page in enumerate(document, start=1):
            text = page.get_text("text").strip()

            pages.append({
                "page_number": page_number,
                "text": text,
                "character_count": len(text),
                "needs_ocr": len(text) < 30
            })
    finally:
        document.close()

    return {
        "filename": pdf_path.name,
        "total_pages": len(pages),
        "pages": pages
    }


def process_all_pdfs():
    """Process original and uploaded PDFs without duplicate extraction."""

    if not RAW_DIR.exists():
        print("PDF source directory does not exist!")
        return

    pdf_files = list(RAW_DIR.rglob("*.pdf"))

    # Process original documents before uploaded copies.
    pdf_files.sort(
        key=lambda path: (
            "uploaded" in [part.lower() for part in path.parts],
            str(path).lower()
        )
    )

    if not pdf_files:
        print("No PDF files found in data/raw!")
        return

    print(f"Found {len(pdf_files)} PDF files.")

    processed_hashes = set()
    used_output_names = {}

    successful = 0
    duplicates = 0
    failed = 0

    for pdf_path in pdf_files:
        try:
            file_hash = calculate_file_hash(pdf_path)

            # Skip identical files, including uploaded copies.
            if file_hash in processed_hashes:
                print(f"SKIPPED DUPLICATE: {pdf_path.name}")
                duplicates += 1
                continue

            processed_hashes.add(file_hash)

            result = extract_pdf(pdf_path)

            # Preserve existing JSON filenames wherever possible.
            output_name = pdf_path.stem

            if output_name in used_output_names:
                output_name = f"{output_name}_{file_hash[:8]}"

            used_output_names[output_name] = file_hash

            result["source_path"] = str(
                pdf_path.relative_to(BASE_DIR)
            )
            result["sha256"] = file_hash

            output_file = OUTPUT_DIR / f"{output_name}.json"

            with open(output_file, "w", encoding="utf-8") as file:
                json.dump(
                    result,
                    file,
                    indent=4,
                    ensure_ascii=False
                )

            print(
                f"SUCCESS: {pdf_path.name} | "
                f"Pages: {result['total_pages']}"
            )

            successful += 1

        except Exception as error:
            print(f"FAILED: {pdf_path.name} | {error}")
            failed += 1

    print("\n" + "=" * 50)
    print("HIGHWAYGUARD AI - EXTRACTION SUMMARY")
    print("=" * 50)
    print(f"Total PDFs found: {len(pdf_files)}")
    print(f"Successfully extracted: {successful}")
    print(f"Duplicate PDFs skipped: {duplicates}")
    print(f"Failed: {failed}")
    print(f"JSON output folder: {OUTPUT_DIR}")
    print("EXTRACTION COMPLETED")


if __name__ == "__main__":
    process_all_pdfs()
