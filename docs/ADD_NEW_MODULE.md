# Checklist: thêm partner module mới

Dùng tài liệu này khi team tạo module mới (ví dụ `invoice_parser`). **Không** copy code từ `processor-v2` — chỉ tuân theo layout và naming.

## 1. Đặt tên

| Khái niệm | Quy ước | Ví dụ |
|----------|---------|-------|
| Thư mục module | `snake_case` | `sample_catalog` |
| `partner_code` | ngắn, không dấu | `catalog` |
| `operation_id` run | `run_job_<module>` | `run_job_sample_catalog` |
| `operation_id` delete | `delete_job_<module>_by_file` | `delete_job_sample_catalog_by_file` |
| HTTP path | `/jobs/<module>` | `/jobs/sample_catalog` |
| Ingestion folder | `<domain>_ingestion` | `catalog_ingestion` |

## 2. Files cần tạo

```
src/processor_template/models/<module>.py
src/processor_template/api/partners/<module>/routes.py
src/processor_template/services/partners/<module>/classifier.py
src/processor_template/services/partners/<module>/engine/runner.py
src/processor_template/services/partners/<module>/knowledge.md
tests/<module>/test_classifier.py
```

## 3. `classifier.py` — bắt buộc export

```python
def run(params: dict) -> dict: ...
def delete_job_by_file(params: dict) -> dict: ...
```

Contract `run(params)`:
- Input: `partner_id`, `file_id`, `file_bytes`, optional `retry`, `source_filename`, `domain_name`
- Success: `{"status": "success", "partner_id", "file_id", "lake_path", ...}`
- Error: `{"status": "error", "detail": "..."}`

## 4. `routes.py` — pattern

- Tạo `APIRouter`
- Gọi `registry.register(...)` cho run + delete
- Decode base64 → gọi classifier
- Map `status == "error"` → `HTTPException(400)`
- **`operation_id` bắt buộc** trên mọi route — FastMCP dùng làm tên MCP tool (xem [docs/MCP.md](MCP.md))

Tham chiếu module mẫu: `api/partners/sample_catalog/routes.py`

## 5. Đăng ký handler

Trong `tools/dispatcher_map.py`:

```python
from processor_template.services.partners.<module>.classifier import run as <module>_run
register_handler("run_job_<module>", <module>_run)
```

## 6. Gắn vào app

Trong `app.py`, thêm router vào `_build_api_router()` (không gắn trực tiếp outer app):

```python
from processor_template.api.partners.<module>.routes import router as <module>_router

def _build_api_router() -> FastAPI:
    ...
    api.include_router(<module>_router)
```

FastMCP tự pick up endpoint mới qua OpenAPI — không cần file MCP riêng.

## 7. Tests tối thiểu

- `test_run_writes_parquet_and_manifest` — gọi trực tiếp `classifier.run`
- `test_endpoint_run_and_delete` — `TestClient` qua HTTP
- (tuỳ chọn) test auto_dispatcher nếu module hỗ trợ extension

Chạy: `poetry run pytest`

## 8. `knowledge.md`

Mô tả cho BI/agent:
- Connector code
- Đường dẫn lake trên disk
- Schema parquet + sample SQL DuckDB

## Anti-patterns (tránh)

- Đặt logic nặng trong `routes.py` — chỉ thuộc `engine/`
- Quên `registry.register` — caller/MCP không thấy tool
- Quên `dispatcher_map` — auto-dispatcher không gọi được
- Hardcode path thay vì dùng `DATA_PATH` + layout `partner=.../project=...`
- Thiếu xử lý `retry` và idempotent `file_id`
