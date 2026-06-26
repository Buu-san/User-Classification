"""Engine: extract PDF text (qua OCR), phân tích bằng 1 model LLM duy nhất
(qua HuggingFace Inference Providers API), và ghi kết quả ra 1 file Excel.

Cấu trúc output (cố định, không phân theo file_id):
    data/output/output.xlsx  -> bảng chi tiết, tích lũy theo file_id

Mỗi lần run_catalog_flow() được gọi cho 1 file_id:
    1) OCR file PDF/CSV (render trang thành ảnh rồi đọc chữ, tránh lỗi
       font/ToUnicode CMap thường gặp ở PDF tiếng Việt xuất từ Word).
    2) Phân tích từng item bằng model LLM duy nhất (Qwen2.5-7B-Instruct,
       gọi qua API — không tải model về máy).
    3) Ghi/append kết quả vào output.xlsx.
"""

from __future__ import annotations

from pathlib import Path
from processor_template import config
import io
import platform
import sys
import unicodedata
import json
import logging
import os
import re
import shutil
import statistics
import time
from typing import Any
from pypdf import PdfReader
import fitz  # PyMuPDF
import pytesseract
from PIL import Image

import pandas as pd
from tqdm import tqdm

logger = logging.getLogger(__name__)


def _configure_tesseract_path() -> None:
    """Tìm và set đường dẫn tới tesseract.exe nếu cần.

    Trên Linux/macOS, `tesseract` thường đã nằm trong PATH sau khi cài qua
    apt/brew, nên pytesseract tự gọi được. Trên Windows, Tesseract OCR
    thường KHÔNG tự thêm vào PATH sau khi cài, nên cần chỉ định rõ đường
    dẫn tới tesseract.exe.

    Thứ tự ưu tiên:
      1) Biến môi trường TESSERACT_CMD (nếu người dùng tự set, ví dụ trong
         .env: TESSERACT_CMD=C:\\Program Files\\Tesseract-OCR\\tesseract.exe)
      2) Nếu `tesseract` đã có trong PATH -> không cần làm gì thêm.
      3) Trên Windows, thử các đường dẫn cài đặt mặc định phổ biến.
    """
    env_path = os.getenv("TESSERACT_CMD")
    if env_path:
        pytesseract.pytesseract.tesseract_cmd = env_path
        return

    if shutil.which("tesseract"):
        return  # đã có trong PATH, không cần set thêm

    if platform.system() == "Windows":
        candidates = [
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        ]
        for candidate in candidates:
            if Path(candidate).exists():
                pytesseract.pytesseract.tesseract_cmd = candidate
                return
        logger.warning(
            "Không tìm thấy tesseract.exe ở các đường dẫn mặc định. "
            "Nếu Tesseract OCR đã được cài ở vị trí khác, hãy set biến môi "
            "trường TESSERACT_CMD trong file .env, ví dụ:\n"
            r'TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe'
        )


_configure_tesseract_path()

TOPIC_LABELS = [
    "Văn hóa",
    "Chính trị",
    "Kinh tế",
    "Xã hội",
    "An ninh",
    "Khác",
]

# Model LLM duy nhất, gọi qua HuggingFace Inference Providers API
# (chat_completion), không tải model về máy.
#
# LƯU Ý: Qwen2.5-1.5B-Instruct và Qwen2.5-3B-Instruct đã được test và bị từ
# chối với lỗi "model_not_supported" qua provider="auto" (chỉ Amazon/
# Microsoft Foundry/Google Cloud hỗ trợ các size này, và các provider đó
# cần liên kết tài khoản cloud riêng, không hoạt động với token HF thông
# thường). Chỉ Qwen2.5-7B-Instruct đã xác nhận chạy được qua provider
# pay-as-you-go tự động, nên dùng model này.
MODEL_NAME = "Qwen/Qwen2.5-7B-Instruct"

DETAIL_COLUMNS = [
    "STT",
    "Họ tên",
    "Ngày phát hiện",
    "Thời gian phát ngôn",
    "Nội dung phát ngôn",
    "Chủ đề",
    "Chủ đề chính",
    "Tần suất hoạt động",
    "Mức độ nguy hiểm",
    "Xu hướng",
    "Đối tượng liên quan",
    "Mô tả liên quan",
    "Nhận định",
    "Đề xuất",
]

# Nhóm cột hiển thị ở dòng header trên cùng (merge theo số cột tương ứng),
# khớp với mẫu báo cáo: THÔNG TIN CƠ BẢN | PHÁT NGÔN CHÍNH | PHÂN TÍCH CHỦ ĐỀ
# | ĐÁNH GIÁ | MỐI LIÊN QUAN | KẾT LUẬN.
DETAIL_COLUMN_GROUPS: list[tuple[str, int]] = [
    ("THÔNG TIN CƠ BẢN", 3),   # STT, Họ tên, Ngày phát hiện
    ("PHÁT NGÔN CHÍNH", 2),    # Thời gian phát ngôn, Nội dung phát ngôn
    ("PHÂN TÍCH CHỦ ĐỀ", 2),   # Chủ đề, Chủ đề chính
    ("ĐÁNH GIÁ", 3),           # Tần suất hoạt động, Mức độ nguy hiểm, Xu hướng
    ("MỐI LIÊN QUAN", 2),      # Đối tượng liên quan, Mô tả liên quan
    ("KẾT LUẬN", 2),           # Nhận định, Đề xuất
]



OCR_DPI = 300  # độ phân giải render trang PDF thành ảnh trước khi OCR
OCR_LANG = "vie"  # gói ngôn ngữ tesseract cho tiếng Việt (cần: apt install tesseract-ocr-vie)


# def _ocr_page_to_text(page: "fitz.Page") -> str:
#     """Render 1 trang PDF thành ảnh độ phân giải cao, rồi OCR bằng tesseract
#     (gói ngôn ngữ 'vie'). Dùng để lấy text ĐÚNG khi PDF có lỗi ToUnicode CMap
#     (font bị lỗi mapping glyph -> Unicode, khiến extract text trực tiếp ra
#     ký tự sai/mojibake, dù bản thân trang PDF hiển thị đúng khi render).
#     """
#     mat = fitz.Matrix(OCR_DPI / 72, OCR_DPI / 72)
#     pix = page.get_pixmap(matrix=mat)
#     img = Image.open(io.BytesIO(pix.tobytes("png")))
#     return pytesseract.image_to_string(img, lang=OCR_LANG)

def _ocr_page_to_text(page):
    mat = fitz.Matrix(OCR_DPI / 72, OCR_DPI / 72)

    pix = page.get_pixmap(matrix=mat)

    img = Image.open(io.BytesIO(pix.tobytes("png")))

    # DEBUG
    Path("debug_pages").mkdir(exist_ok=True)
    img.save(f"debug_pages/page_{page.number+1}.png")

    text = pytesseract.image_to_string(
        img,
        lang="vie",
        config="--oem 3 --psm 6"
    )
    # print(repr(text[:50]))
    # print("=" * 80)
    # print("PAGE", page.number + 1)
    # print(repr(text[:120]))
    # print("=" * 80)

    return text

def _extract_text_from_pdf(file_path: Path) -> str:
    if file_path.suffix.lower() == ".csv":
        try:
            df = pd.read_csv(file_path)
            if df.empty:
                return ""
            lines: list[str] = []
            for _, row in df.iterrows():
                values = [str(v) for v in row.tolist() if pd.notna(v)]
                lines.append(" | ".join(values))
            return "\n".join(lines)
        except Exception:
            return file_path.read_text(encoding="utf-8", errors="replace")

    # Dùng OCR thay cho extract text trực tiếp (fitz.get_text()/pypdf), vì
    # nhiều PDF tiếng Việt có font với bảng ToUnicode CMap bị lỗi khi xuất
    # từ Word/LibreOffice -> extract trực tiếp ra ký tự sai (mojibake), dù
    # trang PDF hiển thị đúng khi render. OCR đọc đúng vì nó "nhìn" ảnh
    # render thật, không phụ thuộc bảng CMap bị lỗi đó.
    try:
        doc = fitz.open(str(file_path))
        text = "\n".join(_ocr_page_to_text(page) for page in doc)
        doc.close()
        if text.strip():
            return text
    except Exception:
        logger.warning("OCR extraction failed, falling back to direct text extraction.", exc_info=True)

    # Fallback: nếu OCR lỗi (vd thiếu tesseract/gói ngôn ngữ), quay lại cách
    # extract trực tiếp cũ, dù có thể bị lỗi font với một số PDF.
    try:
        doc = fitz.open(str(file_path))
        text = "\n".join(page.get_text() for page in doc)
        doc.close()
        return text
    except Exception:
        reader = PdfReader(str(file_path))
        return "\n".join(page.extract_text() or "" for page in reader.pages)


def _clean_text(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r" +\n", "\n", text)
    return text.strip()


def _split_into_items(text: str) -> list[str]:
    """Tách text thành các "bài viết" riêng biệt.

    Nguồn PDF tiếng Việt có thể bị lỗi font (mojibake), khiến chữ "Bài viết"
    biến dạng thành "Bà i viế t" — bị chèn khoảng trắng lạc giữa các âm tiết,
    nên 1 từ gốc bị tách thành nhiều "mảnh từ" ngắn. Pattern dưới đây khoan
    dung với điều đó: chấp nhận tối đa 5 mảnh từ ngắn (≤6 ký tự, không
    khoảng trắng) đứng giữa số thứ tự ("1.") và dấu hai chấm, nên vẫn khớp
    được cả "Bài viết 1:" (đúng chuẩn) và "Bà i viế t 1:" (lỗi font).
    """
    pattern = r"\d+\s*\.\s*(?:\S{1,6}\s+){1,4}\S{1,6}\s*:"
    matches = list(re.finditer(pattern, text))

    if not matches:
        return [text.strip()] if text.strip() else []

    items: list[str] = []
    for idx, match in enumerate(matches):
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        chunk = text[start:end].strip()
        if chunk:
            items.append(chunk)

    return items if items else [text.strip()] if text.strip() else []


def _safe_mean(values: list[float]) -> float:
    return float(sum(values) / len(values)) if values else 0.0


def _safe_p95(values: list[float]) -> float:
    if not values:
        return 0.0
    if len(values) < 20:
        return float(max(values))
    return float(statistics.quantiles(values, n=20)[18])


def _infer_person_name(text: str, fallback: str) -> str:
    match = re.search(r"Đối tượng\s+([A-ZÀ-Ỵ][^0-9:\n]{1,80})", text)
    if match:
        return match.group(1).strip().rstrip(".")
    match = re.search(r"^\s*1\.\s*([A-ZÀ-Ỵ][^:\n]{1,80})", text, flags=re.MULTILINE)
    if match:
        return match.group(1).strip().rstrip(".")
    return fallback


def _infer_detected_date(text: str) -> str:
    match = re.search(r"\b(\d{1,2}/\d{1,2}/\d{4})\b", text)
    if match:
        return match.group(1)
    match = re.search(r"Tháng\s+\d{1,2}/\d{4}", text, flags=re.IGNORECASE)
    if match:
        return match.group(0)
    return ""


_EMOJI_PATTERN = re.compile(
    "["
    "\U0001F1E6-\U0001F1FF"  # cờ quốc gia (regional indicators)
    "\U0001F300-\U0001F5FF"  # ký hiệu & pictograph
    "\U0001F600-\U0001F64F"  # emoticons
    "\U0001F680-\U0001F6FF"  # transport & map
    "\U0001F700-\U0001F77F"
    "\U0001F780-\U0001F7FF"
    "\U0001F800-\U0001F8FF"
    "\U0001F900-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "\U00002600-\U000026FF"  # misc symbols (vd ❤ nằm trong dải này khi không có variation selector)
    "\U00002700-\U000027BF"  # dingbats (vd ❤️ U+2764 + U+FE0F)
    "\U0000FE00-\U0000FE0F"  # variation selectors (đi kèm emoji dạng ❤️)
    "]+",
    flags=re.UNICODE,
)


def _strip_emoji_and_symbols(text: str) -> str:
    """Loại bỏ emoji/icon khỏi text, làm lớp an toàn bổ sung — không phụ
    thuộc hoàn toàn vào việc LLM tuân thủ đúng chỉ dẫn trong prompt."""
    cleaned = _EMOJI_PATTERN.sub("", text)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return cleaned.strip()


# =========================================================
# Gọi LLM qua HuggingFace Inference Providers API (InferenceClient)
# Không tải model về máy -> không cần GPU/VRAM local.
# =========================================================

_CLIENT_CACHE: dict[str, Any] = {}


def _get_client(model_name: str):
    """Cache 1 InferenceClient cho mỗi model_name trong quá trình chạy
    (process), để không phải khởi tạo lại mỗi lần gọi."""
    if model_name in _CLIENT_CACHE:
        return _CLIENT_CACHE[model_name], True

    from huggingface_hub import InferenceClient

    print(f"  [client] Đang khởi tạo InferenceClient cho model: {model_name} ...", flush=True)
    client = InferenceClient(
        model=model_name,
        token=config.HF_TOKEN,
        provider="auto",
        timeout=120,  # giây — nếu provider không phản hồi trong 120s, raise lỗi rõ ràng thay vì treo vô hạn
    )
    print(f"  [client] Đã tạo InferenceClient cho model: {model_name}", flush=True)
    _CLIENT_CACHE[model_name] = client
    return client, False


def clear_client_cache() -> None:
    """Xoá cache InferenceClient (hiếm khi cần, vd nếu muốn đổi provider)."""
    _CLIENT_CACHE.clear()


def _build_extraction_prompt(text: str) -> str:
    return f"""
Bạn là chuyên gia phân tích nội dung.

Phân tích bài viết sau và trả về DUY NHẤT JSON hợp lệ, không thêm giải thích,
không thêm markdown.

Schema:

QUY TẮC NGÔN NGỮ TUYỆT ĐỐI:
- Output phải là tiếng Việt 100%.
- Mọi đoạn tiếng Anh/Trung/Nhật trong input phải được DỊCH sang tiếng Việt trước khi xử lý.
- KHÔNG được sao chép bất kỳ ký tự Trung/Nhật/Hàn nào vào output.

{{
    "person_name":"",
    "detected_date":"",
    "statement_time":"",
    "statement":"",
    "topic":"",
    "main_topic":"",
    "activity_frequency":"",
    "risk_level":"",
    "trend":"",
    "related_objects":"",
    "relation_description":"",
    "assessment":"",
    "recommendation":""
}}

Quy tắc riêng cho trường "statement":
- "statement" PHẢI là bản TÓM TẮT ngắn gọn (khoảng 1-2 câu) nội dung chính
  của bài viết, KHÔNG chép lại gần như toàn bộ văn bản gốc.
- Viết bằng tiếng Việt chuẩn, đúng ngữ pháp, đúng dấu câu.
- KHÔNG đưa emoji, icon, ký hiệu đặc biệt (🇻🇳, ❤️, 🥰, #, @, ...) vào
  "statement" — chỉ giữ lại chữ và dấu câu thông thường (period, comma,
  dấu ngoặc kép thông thường).
- Giữ đúng tên riêng, số liệu, ngày tháng quan trọng nếu có trong bài viết.

Quy tắc cho "topic":

topic chỉ được chọn:
- Văn hóa
- Chính trị
- Kinh tế
- Xã hội
- An ninh
- Khác

risk_level chỉ được chọn:
- Không
- Thấp
- Trung bình
- Cao

trend chỉ được chọn:
- Tăng
- Giảm
- Ổn định

Bài viết:

{text}
"""


def _parse_json_response(raw: str) -> dict[str, Any]:
    text = raw.strip()
    text = re.sub(r"^```(?:json)?", "", text).strip()
    text = re.sub(r"```$", "", text).strip()

    try:
        return json.loads(text)
    except Exception:
        pass

    try:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            return {}
        return json.loads(match.group(0))
    except Exception:
        return {}


def _empty_extraction() -> dict[str, str]:
    return {
        "person_name": "",
        "detected_date": "",
        "statement_time": "",
        "statement": "",
        "topic": "Khác",
        "main_topic": "",
        "activity_frequency": "",
        "risk_level": "",
        "trend": "",
        "related_objects": "",
        "relation_description": "",
        "assessment": "",
        "recommendation": "",
    }


def _extract_information(
    model_name: str,
    text: str,
    full_text: str,
) -> tuple[dict[str, Any], bool]:
    """Gọi LLM qua HuggingFace Inference Providers API để phân tích 1 item.

    Trả về (data, success). success=False nếu API lỗi hoặc model không trả
    về JSON hợp lệ -> dùng _empty_extraction() làm fallback, vẫn điền được
    person_name/detected_date bằng regex để pipeline không mất dữ liệu cơ
    bản.
    """
    if not config.HF_TOKEN:
        logger.warning("HF_TOKEN chưa được thiết lập (.env); dùng fallback rỗng.")
        data = _empty_extraction()
        data["person_name"] = _infer_person_name(full_text, fallback="Unknown")
        data["detected_date"] = _infer_detected_date(full_text)
        data["statement"] = text[:500]
        return data, False

    try:
        client, was_cached = _get_client(model_name)
        prompt = _build_extraction_prompt(text)

        request_start = time.perf_counter()
        completion = client.chat_completion(
            messages=[{"role": "user", "content": prompt}],
            max_tokens=512,
            temperature=0.2,
        )
        request_elapsed = time.perf_counter() - request_start
        raw = completion.choices[0].message.content or ""
        print(f"    [api] {model_name} -> phản hồi sau {request_elapsed:.1f}s", flush=True)

        data = _parse_json_response(raw)
        success = bool(data)

        if not success:
            print(f"    [api] {model_name} -> KHÔNG parse được JSON, raw (200 ký tự đầu): {raw[:200]!r}", flush=True)

        if not data:
            data = _empty_extraction()
            data["statement"] = text[:500]

        if not data.get("person_name"):
            data["person_name"] = _infer_person_name(full_text, fallback="Unknown")

        if not data.get("detected_date"):
            data["detected_date"] = _infer_detected_date(full_text)

        return data, success

    except Exception as exc:
        print(f"    [api] {model_name} -> LỖI: {type(exc).__name__}: {exc}", flush=True)
        logger.warning("Extraction failed for model %s: %s", model_name, exc)
        data = _empty_extraction()
        data["person_name"] = _infer_person_name(full_text, fallback="Unknown")
        data["detected_date"] = _infer_detected_date(full_text)
        data["statement"] = text[:500]
        return data, False


def _build_rows_for_model(
    *,
    model_name: str,
    items: list[str],
    source_name: str,
    base_text: str,
) -> list[dict[str, Any]]:
    print(f"\n[model] Bắt đầu xử lý {len(items)} item(s) với model: {model_name}", flush=True)

    rows: list[dict[str, Any]] = []

    progress = tqdm(
        enumerate(items, start=1),
        total=len(items),
        desc="Phân tích item",
        unit="item",
        file=sys.stdout,
    )

    for index, item_text in progress:
        progress.set_postfix_str(f"item {index}/{len(items)}")
        data, success = _extract_information(model_name, item_text, base_text)

        rows.append(
            {
                "STT": index,
                "Họ tên": data.get("person_name", ""),
                "Ngày phát hiện": data.get("detected_date", ""),
                "Thời gian phát ngôn": data.get("statement_time", ""),
                "Nội dung phát ngôn": _strip_emoji_and_symbols(data.get("statement", item_text) or item_text),
                "Chủ đề": data.get("topic", ""),
                "Chủ đề chính": data.get("main_topic", ""),
                "Tần suất hoạt động": data.get("activity_frequency", ""),
                "Mức độ nguy hiểm": data.get("risk_level", ""),
                "Xu hướng": data.get("trend", ""),
                "Đối tượng liên quan": data.get("related_objects", ""),
                "Mô tả liên quan": data.get("relation_description", ""),
                "Nhận định": data.get("assessment", ""),
                "Đề xuất": data.get("recommendation", ""),
            }
        )

    print(f"[model] Hoàn tất xử lý {len(items)} item(s).", flush=True)

    return rows


def _count_input_records(file_path: Path, text: str, items: list[str]) -> int:
    if file_path.suffix.lower() == ".csv":
        try:
            df = pd.read_csv(file_path)
            return int(len(df))
        except Exception:
            return int(len(items))
    return int(len(items))


# =========================================================
# Đọc/ghi xlsx (append)
# =========================================================

def _read_existing_excel(path: Path, expected_columns: list[str]) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=expected_columns)
    try:
        df = pd.read_excel(path)
    except Exception:
        logger.warning("Could not read existing excel at %s, starting fresh", path)
        return pd.DataFrame(columns=expected_columns)
    return df


def _upsert_rows_into_excel(
    path: Path,
    new_rows: list[dict[str, Any]],
    expected_columns: list[str],
    sheet_name: str,
) -> Path:
    """Đọc file xlsx hiện có (nếu có) -> append rows mới -> ghi đè lại file.

    Luôn ghi file kể cả khi new_rows rỗng, để đảm bảo file tồn tại với header
    chuẩn ngay từ lần chạy đầu tiên. Nếu expected_columns có cột "STT", cột
    này được đánh lại liên tục từ 1 -> hết theo đúng thứ tự dòng trong bảng
    (global toàn bộ file), không phải đánh riêng theo từng file_id.
    """
    existing_df = _read_existing_excel(path, expected_columns)

    new_df = pd.DataFrame(new_rows, columns=expected_columns) if new_rows else pd.DataFrame(columns=expected_columns)

    combined_df = pd.concat([existing_df, new_df], ignore_index=True)

    ordered_cols = [c for c in expected_columns if c in combined_df.columns]
    remaining_cols = [c for c in combined_df.columns if c not in ordered_cols]
    combined_df = combined_df[ordered_cols + remaining_cols]

    if "STT" in combined_df.columns and not combined_df.empty:
        combined_df["STT"] = range(1, len(combined_df) + 1)

    path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        combined_df.to_excel(writer, index=False, sheet_name=sheet_name)

    return path


def run_catalog_flow(file_path: Path, output_dir: Path, file_id: str) -> dict[str, object]:
    """Phân tích 1 file PDF/CSV bằng model LLM duy nhất (qua HuggingFace
    Inference Providers API), rồi append/update kết quả vào output.xlsx.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    logger.info("Processing file: %s", file_path)
    print(f"\n=== Bắt đầu xử lý file_id='{file_id}' ({file_path}) ===", flush=True)

    print("[step] Đang trích xuất text từ file (OCR)...", flush=True)
    text = _clean_text(_extract_text_from_pdf(file_path))
    print(f"[step] Trích xuất xong, độ dài text: {len(text)} ký tự", flush=True)

    items = _split_into_items(text)
    if not items and text:
        items = [text]
    print(f"[step] Tách được {len(items)} item(s) để phân tích", flush=True)

    # base_text dùng cho _infer_person_name/_infer_detected_date (regex).
    base_text = "\n".join(items) if items else text

    try:
        rows = _build_rows_for_model(
            model_name=MODEL_NAME,
            items=items,
            source_name=file_path.name,
            base_text=base_text,
        )
    except Exception:
        logger.exception("Phân tích thất bại cho model %s", MODEL_NAME)
        rows = []

    output_path = output_dir / "output.xlsx"
    print(f"[step] Đang ghi {output_path} ...", flush=True)
    _upsert_rows_into_excel(
        output_path,
        rows,
        expected_columns=DETAIL_COLUMNS,
        sheet_name="output",
    )
    print(f"[step] Đã ghi: {output_path}", flush=True)

    print(f"=== Hoàn tất file_id='{file_id}' ===\n", flush=True)

    return {
        "output_path": str(output_path),
        "row_count": int(_count_input_records(file_path, text, items)),
        "columns": DETAIL_COLUMNS,
    }