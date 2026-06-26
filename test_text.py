"""Test NHANH phần extract text/OCR + tách items, KHÔNG gọi LLM/API.

Mục đích: kiểm tra xem _extract_text_from_pdf() và _split_into_items() đã
cho ra text đúng (hết lỗi font/mojibake) hay chưa, TRƯỚC khi chạy toàn bộ
pipeline (vốn tốn token/tiền do gọi HuggingFace Inference Providers).

Cách dùng:
    python test_text.py /duong/dan/file.pdf
    python test_text.py /duong/dan/file.csv

Nếu không truyền đường dẫn, mặc định quét toàn bộ file trong data/input/.
"""

from __future__ import annotations

import sys
from pathlib import Path

from processor_template.services.partners.sample_catalog.engine import runner


def test_file(file_path: Path) -> None:
    print(f"\n{'=' * 70}")
    print(f"FILE: {file_path}")
    print("=" * 70)

    if not file_path.exists():
        print(f"  [LỖI] File không tồn tại: {file_path}")
        return

    print("\n--- Bước 1: Extract text ---")
    text = runner._extract_text_from_pdf(file_path)
    print(f"Độ dài text thô: {len(text)} ký tự")
    print("--- 500 ký tự đầu (text thô, TRƯỚC _clean_text) ---")
    print(text[:500])

    print("\n--- Bước 2: Clean text ---")
    cleaned = runner._clean_text(text)
    print(f"Độ dài sau khi clean: {len(cleaned)} ký tự")

    print("\n--- Bước 3: Tách items ---")
    items = runner._split_into_items(cleaned)
    if not items and cleaned:
        items = [cleaned]
    print(f"Số item(s) tách được: {len(items)}")

    for i, item in enumerate(items, start=1):
        print(f"\n  --- Item {i} ({len(item)} ký tự) ---")
        preview = item[:300] + ("..." if len(item) > 300 else "")
        print(f"  {preview}")

    print("\n--- Kiểm tra nhanh dấu hiệu lỗi font (mojibake) ---")
    # Heuristic: lỗi font đặc trưng có rất nhiều âm tiết 1 ký tự bị tách lìa
    # (ví dụ "Bà i" thay vì "Bài", "thà t" thay vì "thật"). Đếm tỷ lệ các
    # "từ" chỉ có 1 ký tự (sau khi tách theo khoảng trắng) - văn bản tiếng
    # Việt bình thường có rất ít từ 1 ký tự (chủ yếu là số/dấu câu lẻ).
    words = cleaned.split()
    one_char_words = [w for w in words if len(w) == 1 and w.isalpha()]
    ratio = len(one_char_words) / len(words) if words else 0.0
    print(f"  Tỷ lệ 'từ' chỉ có 1 ký tự chữ cái: {ratio:.1%} ({len(one_char_words)}/{len(words)})")
    if ratio > 0.05:
        print("  [CẢNH BÁO] Tỷ lệ cao bất thường -> khả năng cao text vẫn bị lỗi font/mojibake.")
    else:
        print("  [OK] Tỷ lệ thấp, không có dấu hiệu lỗi font rõ ràng.")


def main() -> None:
    args = sys.argv[1:]

    if args:
        paths = [Path(p) for p in args]
    else:
        input_dir = Path("data/input")
        if not input_dir.exists():
            print(f"Không tìm thấy thư mục {input_dir} và không có đường dẫn nào được truyền vào.")
            print("Cách dùng: python test_text.py /duong/dan/file.pdf [file2.pdf ...]")
            return
        paths = sorted(input_dir.glob("*.pdf")) + sorted(input_dir.glob("*.csv"))
        if not paths:
            print(f"Không tìm thấy file .pdf/.csv nào trong {input_dir}")
            return
        print(f"Không truyền đường dẫn cụ thể -> quét toàn bộ {len(paths)} file trong {input_dir}")

    for path in paths:
        test_file(path)


if __name__ == "__main__":
    main()