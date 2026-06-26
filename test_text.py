"""
Debug tool cho OCR + Clean + Split.

Có thể test từng bước hoặc toàn bộ pipeline mà KHÔNG gọi LLM.

Ví dụ:

# Test toàn bộ thư mục data/input
python test_text.py

# Test 1 file
python test_text.py data/input/sample.pdf

# Chỉ OCR
python test_text.py sample.pdf --ocr

# OCR + Clean
python test_text.py sample.pdf --ocr --clean

# Chỉ Split
python test_text.py sample.pdf --split

# Lưu toàn bộ debug ra thư mục debug/
python test_text.py sample.pdf --save

# In đầy đủ item
python test_text.py sample.pdf --verbose

# Chỉ xem item số 5
python test_text.py sample.pdf --item 5
"""

from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path
import fitz
from processor_template.services.partners.sample_catalog.engine import runner


# =====================================================
# Utility
# =====================================================

def hr():
    print("=" * 80)


def save(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


# =====================================================
# OCR
# =====================================================

def run_ocr(file_path: Path):
    print("\n[STEP] OCR")
    text = runner._extract_text_from_pdf(file_path)

    print("Length:", len(text))
    print(text[:500])

    return text


# =====================================================
# CLEAN
# =====================================================

def run_clean(text: str):
    print("\n[STEP] CLEAN")

    cleaned = runner._clean_text(text)

    print("Length:", len(cleaned))
    print(cleaned[:500])

    return cleaned

# =====================================================
# TEST PARSER
# =====================================================

import json

def run_parse(file_path: Path):
    """
    Nếu là PDF:
        OCR -> Split -> gọi LLM -> lưu raw response -> parse

    Nếu là txt/json:
        Parse trực tiếp.
    """

    print("\n[STEP] PARSE")

    # ==========================================
    # MODE 1: Parse file raw LLM
    # ==========================================
    if file_path.suffix.lower() in (".txt", ".json"):

        raw = file_path.read_text(
            encoding="utf-8",
            errors="replace",
        )

        print("Raw length:", len(raw))
        print("-" * 80)
        print(raw[:500])
        print("-" * 80)

        data = runner._parse_json_response(raw)

        if data:
            print("\n✅ Parse thành công\n")
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            print("\n❌ Parse thất bại")

        return

    # ==========================================
    # MODE 2: PDF -> LLM
    # ==========================================

    raw = runner._extract_text_from_pdf(file_path)
    clean = runner._clean_text(raw)

    items = runner._split_into_items(clean)

    if not items:
        items = [clean]

    debug_dir = Path("debug") / file_path.stem / "llm_raw"
    debug_dir.mkdir(parents=True, exist_ok=True)

    for i, item in enumerate(items, start=1):

        print(f"\n===== ITEM {i} =====")

        client, _ = runner._get_client(runner.MODEL_NAME)

        prompt = runner._build_extraction_prompt(item)

        completion = client.chat_completion(
            messages=[
                {
                    "role": "user",
                    "content": prompt,
                }
            ],
            max_tokens=512,
            temperature=0.2,
        )

        raw_output = completion.choices[0].message.content or ""

        # lưu raw
        out = debug_dir / f"item_{i:03d}.txt"
        out.write_text(raw_output, encoding="utf-8")

        print(f"Đã lưu: {out}")

        data = runner._parse_json_response(raw_output)

        if data:
            print("✅ Parse OK")
        else:
            print("❌ Parse FAIL")
# =====================================================
# REGEX
# =====================================================

def run_regex(cleaned: str):

    print("\n[STEP] REGEX")

    pattern = r"\d+\s*\.\s*(?:\S{1,6}\s+){1,4}\S{1,6}\s*:"

    matches = list(re.finditer(pattern, cleaned))

    print("Regex matches:", len(matches))

    for i, m in enumerate(matches[:20], start=1):
        print(
            f"{i}.",
            cleaned[m.start():m.end()]
        )

    return matches


# =====================================================
# SPLIT
# =====================================================

def run_split(cleaned: str):

    print("\n[STEP] SPLIT")

    items = runner._split_into_items(cleaned)

    if not items and cleaned:
        items = [cleaned]

    print("Items:", len(items))

    lengths = [len(x) for x in items]

    if lengths:
        print("Min:", min(lengths))
        print("Max:", max(lengths))
        print("Avg:", sum(lengths) / len(lengths))

    return items


# =====================================================
# REPORT
# =====================================================

def report(items):

    print("\n[REPORT]")

    if not items:
        print("Không có item")
        return

    long_items = 0

    for i, item in enumerate(items, 1):

        if len(item) > 5000:
            print(
                f"[WARNING] Item {i} rất dài ({len(item)} chars)"
            )
            long_items += 1

    print("Total items:", len(items))
    print("Long items:", long_items)


# =====================================================
# SAVE
# =====================================================

def save_debug(
        debug_dir: Path,
        raw: str,
        clean: str,
        items: list[str],
):

    if debug_dir.exists():
        shutil.rmtree(debug_dir)

    debug_dir.mkdir(parents=True)

    save(debug_dir / "01_raw.txt", raw)

    save(debug_dir / "02_clean.txt", clean)

    items_dir = debug_dir / "items"

    items_dir.mkdir()

    report_lines = []

    report_lines.append(f"Raw length: {len(raw)}")
    report_lines.append(f"Clean length: {len(clean)}")
    report_lines.append(f"Items: {len(items)}")
    report_lines.append("")

    for i, item in enumerate(items, 1):

        save(
            items_dir / f"item_{i:03d}.txt",
            item
        )

        report_lines.append(
            f"Item {i}: {len(item)} chars"
        )

    save(
        debug_dir / "report.txt",
        "\n".join(report_lines)
    )


# =====================================================
# PROCESS
# =====================================================

def process_file(file_path: Path, args):

    hr()
    print(file_path)
    hr()

    if args.pdf_info:
        inspect_pdf(file_path)
        return
    
    if args.parse:
        run_parse(file_path)
        return
    
    raw = runner._extract_text_from_pdf(file_path)

    clean = runner._clean_text(raw)

    if args.ocr:

        print(raw[:1000])

    if args.clean:

        print(clean[:1000])

    if args.regex:

        run_regex(clean)

    items = runner._split_into_items(clean)

    if not items and clean:
        items = [clean]

    if args.split:

        print("\nItems:", len(items))

        for i, item in enumerate(items, 1):

            if args.item is not None:

                if i != args.item:
                    continue

            print("\n")
            hr()
            print(f"ITEM {i}")
            hr()

            if args.verbose:
                print(item)
            else:
                print(item[:500])

    report(items)

    if args.save:

        save_debug(
            Path("debug") / file_path.stem,
            raw,
            clean,
            items,
        )

        print(
            f"\nDebug saved -> debug/{file_path.stem}"
        )

def inspect_pdf(file_path: Path) -> None:
    """Kiểm tra PDF là text hay scan."""
    print("\n[STEP] PDF INFO")

    try:
        doc = fitz.open(file_path)
    except Exception as e:
        print(f"Không mở được PDF: {e}")
        return

    print(f"Tổng số trang: {len(doc)}")

    total_chars = 0

    for i, page in enumerate(doc):
        text = page.get_text()

        chars = len(text.strip())
        total_chars += chars

        print(f"\n--- Page {i+1} ---")
        print(f"Text chars : {chars}")

        if chars == 0:
            print("=> Không có text layer (khả năng là PDF scan)")
        else:
            print("=> Có text layer")

            preview = text[:200].replace("\n", "\\n")
            print("Preview:")
            print(preview)

    print("\n========== KẾT LUẬN ==========")

    if total_chars == 0:
        print("PDF KHÔNG có text layer -> pipeline phải dùng OCR.")
    else:
        print(f"PDF có text layer ({total_chars} chars).")
        print("Nếu vẫn mất số '1.' thì lỗi nằm ở bước extract hoặc cấu trúc PDF, KHÔNG phải OCR.")

# =====================================================
# MAIN
# =====================================================

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "files",
        nargs="*",
        help="pdf/csv"
    )

    parser.add_argument(
        "--ocr",
        action="store_true"
    )

    parser.add_argument(
        "--clean",
        action="store_true"
    )

    parser.add_argument(
        "--split",
        action="store_true"
    )

    parser.add_argument(
        "--regex",
        action="store_true"
    )

    parser.add_argument(
        "--save",
        action="store_true"
    )

    parser.add_argument(
        "--verbose",
        action="store_true"
    )

    parser.add_argument(
        "--item",
        type=int,
    )

    parser.add_argument(
        "--pdf-info",
        action="store_true",
        help="Kiểm tra PDF là text hay scan."
    )

    parser.add_argument(
        "--parse",
        action="store_true",
        help="Test parser từ raw LLM response"
    )

    args = parser.parse_args()

    if args.files:

        paths = [Path(x) for x in args.files]

    else:

        input_dir = Path("data/input")

        paths = sorted(input_dir.glob("*.pdf"))

        paths += sorted(input_dir.glob("*.csv"))

    for path in paths:

        process_file(path, args)


if __name__ == "__main__":
    main()