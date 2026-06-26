from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from processor_template.services.partners.sample_catalog.classifier import run

INPUT_DIR = ROOT / "data" / "input"

def main():
    pdf_files = sorted(INPUT_DIR.glob("*.pdf"))
    if not pdf_files:
        print(f"No PDF found in {INPUT_DIR}")
        return

    for pdf_path in pdf_files:
        file_id = pdf_path.stem
        print(f"Processing: {pdf_path.name}")

        result = run({
            "partner_id": "demo",
            "file_id": file_id,
            "file_bytes": pdf_path.read_bytes(),
            "source_filename": pdf_path.name,
            "retry": True,
            "project_name": "default_project",
        })

        print(result)

if __name__ == "__main__":
    main()