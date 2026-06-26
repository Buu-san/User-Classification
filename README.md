# PDF Social Object Benchmark Processor

Internal processor service dùng để xử lý tài liệu PDF (hoặc CSV), OCR nội dung, phân tích bằng LLM thông qua HuggingFace Inference API và xuất kết quả ra Excel.

Service được thiết kế theo kiến trúc của `processor-v2`, sử dụng FastAPI và FastMCP để backend có thể gọi thông qua HTTP hoặc MCP.

---

# Features

* OCR PDF bằng **Tesseract OCR**
* Hỗ trợ PDF tiếng Việt bị lỗi font (ToUnicode CMap)
* Phân tích nội dung bằng **một model LLM duy nhất**
* Xuất kết quả ra Excel (`output.xlsx`)
* Lưu manifest cho từng lần chạy
* REST API
* FastMCP
* Auto dispatcher
* Docker + GitLab CI

---

# Project Structure

```
processor-service-template
│
├── data/
│   ├── input/          # File đầu vào
│   ├── output/         # output.xlsx
│   └── jobs/           # manifest theo file_id
│
├── docs/
│
├── src/
│   └── processor_template/
│       ├── api/
│       ├── models/
│       ├── services/
│       │   ├── partners/
│       │   │   └── sample_catalog/
│       │   │       ├── classifier.py
│       │   │       └── engine/
│       │   │           └── runner.py
│       │   └── shared/
│       └── tools/
│
├── tests/
│
├── demo.py
├── test_text.py
├── Dockerfile
├── docker-compose.yml
└── README.md
```

---

# Processing Flow

```
Backend
    │
    ▼
POST /jobs/sample_catalog
    │
    ▼
classifier.run()
    │
    ▼
run_catalog_flow()
    │
    ├── OCR PDF
    ├── Extract text
    ├── Split thành từng item
    ├── Gọi HuggingFace LLM
    ├── Parse JSON
    └── Ghi output.xlsx
```

---

# Installation

Copy file môi trường

```bash
cp .env.sample .env
```

Cài package

```bash
python -m pip install -e ".[dev]"
```

Chạy test

```bash
pytest
```

Khởi động service

```bash
python cli.py app --reload
```

Swagger

```
http://localhost:8000/docs
```

---

# Environment Variables

Ví dụ `.env`

```
HF_TOKEN=hf_xxxxxxxxxxxxxxxxx

DATA_PATH=./data

LOG_LEVEL=INFO

MAX_FILE_BYTES=52428800

MCP_HTTP_PATH=/mcp

TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
```

> `TESSERACT_CMD` chỉ cần trên Windows nếu Tesseract chưa nằm trong PATH.

---

# API

## Run Job

```
POST /jobs/sample_catalog
```

Request

```json
{
    "partner_id":"demo",
    "file_id":"sample001",
    "file_content":"<base64>",
    "source_filename":"document.pdf",
    "retry":false
}
```

Response

```json
{
    "status":"success",
    "partner_id":"demo",
    "file_id":"sample001",
    "output_path":"data/output/output.xlsx",
    "manifest_path":"data/jobs/sample001.json"
}
```

---

## Delete Job

```
DELETE /jobs/sample_catalog
```

Request

```json
{
    "partner_id":"demo",
    "file_id":"sample001"
}
```

---

## Health

```
GET /health
```

---

# Output

Sau mỗi lần chạy sẽ sinh

```
data/
├── input/
│   sample001.pdf
│
├── jobs/
│   sample001.json
│
└── output/
    output.xlsx
```

`output.xlsx` sẽ được append liên tục thay vì tạo file mới.

---

# OCR

Pipeline OCR

```
PDF
    │
    ▼
PyMuPDF render 300 DPI
    │
    ▼
Pillow
    │
    ▼
Tesseract OCR (vie)
    │
    ▼
Unicode text
```

Nếu OCR thất bại, hệ thống sẽ fallback sang

* PyMuPDF get_text()
* pypdf extract_text()

---

# LLM

Hiện tại sử dụng

```
Qwen/Qwen2.5-7B-Instruct
```

thông qua

```
HuggingFace Inference Providers API
```

Không tải model về máy nên không cần GPU.

---

# Demo

Repository có sẵn file

```
demo.py
```

để chạy thử pipeline mà **không cần gọi API**.

Ví dụ

```bash
python demo.py
```

Script sẽ

* đọc file PDF trong `data/input`
* OCR
* gọi HuggingFace API
* sinh

```
data/output/output.xlsx
```

để kiểm tra kết quả.

---

# Kiểm tra lỗi font

Repository có sẵn

```
test_text.py
```

Dùng để kiểm tra quá trình OCR và phát hiện lỗi font của PDF.

Chạy

```bash
python test_text.py
```

Nếu text hiển thị đúng tiếng Việt thì OCR hoạt động chính xác.

Nếu xuất hiện ký tự lỗi (mojibake) thì cần kiểm tra:

* Tesseract OCR
* gói ngôn ngữ `vie`
* font PDF

---

# Docker

Build

```bash
make docker-build
```

Run

```bash
make docker-run
```

Hoặc

```bash
docker compose up
```

---

# Testing

Toàn bộ test

```bash
pytest
```

Test classifier

```bash
pytest tests/sample_catalog -q
```

---

# Technologies

* Python 3.11+
* FastAPI
* FastMCP
* HuggingFace Inference API
* PyMuPDF
* pypdf
* pytesseract
* Pillow
* pandas
* openpyxl
* Docker
* GitLab CI

---

# Data Flow

```
PDF
   │
   ▼
OCR
   │
   ▼
Clean Text
   │
   ▼
Split Items
   │
   ▼
LLM Analysis
   │
   ▼
JSON Parsing
   │
   ▼
Excel Writer
   │
   ▼
output.xlsx
```
