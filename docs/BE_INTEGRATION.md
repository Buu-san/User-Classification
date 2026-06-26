# BE Integration — Contract gọi processor module

Service này là **internal processor** — các service BE khác gọi qua HTTP (hoặc import `classifier` khi test). Không phải API public cho browser/FE.

## Ai gọi ai

```
┌──────────────────┐     HTTP JSON      ┌─────────────────────────┐
│  BE service      │ ─────────────────► │  processor (template)   │
│  (tag, upload,   │   /jobs/<module>   │  routes → classifier  │
│   orchestrator)  │ ◄───────────────── │  → engine → DATA_PATH   │
└──────────────────┘   {status, ...}    └─────────────────────────┘
```

DevOps (deploy, scale, auth network) **không thuộc scope template** — team hạ tầng lo phần đó.

---

## Contract chung mọi module

### Run job

**`POST /jobs/<module_name>`** — `operation_id`: `run_job_<module_name>`

| Field | Type | Bắt buộc | Mô tả |
|-------|------|----------|-------|
| `partner_id` | string | Có | ID tenant/partner |
| `file_id` | string | Có | ID file duy nhất trong partner (idempotent) |
| `file_content` | string | Có | Nội dung file **base64** (có thể có prefix `data:...;base64,`) |
| `source_filename` | string | Không | Tên gốc (dùng detect extension) |
| `retry` | bool | Không | `true` → ghi đè job đã tồn tại |
| `domain_name` | string | Không | Tên project → partition `project={slug}` |

**Success (200):**

```json
{
  "status": "success",
  "partner_id": "demo",
  "file_id": "catalog_001",
  "lake_path": "/data/partner=demo/project=default_project/.../lake",
  "row_count": 2
}
```

**Business error (400):** `{ "detail": "..." }` — ví dụ file_id trùng, CSV thiếu cột.

**Payload quá lớn (413):** vượt `MAX_FILE_BYTES`.

### Delete job

**`DELETE /jobs/<module_name>`** — `operation_id`: `delete_job_<module_name>_by_file`

| Field | Type | Bắt buộc |
|-------|------|----------|
| `partner_id` | string | Có |
| `file_id` | string | Có |
| `domain_name` | string | Không |

### Lấy danh sách tool theo partner

**`POST /partners/tools`**

```json
{ "partner_code": "catalog", "partner_id": "optional" }
```

Trả về metadata tool (`name`, `supported_extensions`, `on_delete_action`, ...) — BE dùng để biết module nào available.

### Auto-dispatcher

**`POST /jobs/auto_dispatcher`** — BE gửi file + `partner_code`, service chọn tool theo extension file.

---

## Ví dụ: BE gọi bằng `httpx`

```python
import base64
import httpx

PROCESSOR_URL = "http://processor.internal:8000"

def run_catalog_job(partner_id: str, file_id: str, file_bytes: bytes, filename: str) -> dict:
    response = httpx.post(
        f"{PROCESSOR_URL}/jobs/sample_catalog",
        json={
            "partner_id": partner_id,
            "file_id": file_id,
            "file_content": base64.standard_b64encode(file_bytes).decode("ascii"),
            "source_filename": filename,
            "retry": False,
        },
        timeout=120.0,
    )
    response.raise_for_status()
    body = response.json()
    if body.get("status") != "success":
        raise RuntimeError(body.get("detail", "processor error"))
    return body
```

---

## Gọi trực tiếp `classifier` (test / cùng process)

Trong pytest hoặc script nội bộ, có thể bỏ qua HTTP:

```python
from processor_template.services.partners.sample_catalog.classifier import run

result = run({
    "partner_id": "demo",
    "file_id": "catalog_001",
    "file_bytes": csv_bytes,
    "source_filename": "catalog.csv",
})
assert result["status"] == "success"
```

**Quy tắc:** logic business luôn nằm trong `classifier.run` / `delete_job_by_file` — route chỉ là adapter HTTP.

---

## `classifier.run(params)` — contract Python

| Key | Type | Ghi chú |
|-----|------|---------|
| `partner_id` | str | Validate path-safe |
| `file_id` | str | Validate path-safe |
| `file_bytes` | bytes | Bắt buộc cho run |
| `retry` | bool | Optional |
| `source_filename` | str | Optional |
| `domain_name` | str | Optional |

**Return luôn là dict:**

- `{"status": "success", ...}` 
- `{"status": "error", "detail": "..."}` — route map sang HTTP 400

---

## MCP (tuỳ chọn)

Nếu BE/agent nội bộ dùng MCP thay vì REST thuần: cùng contract, tools = `operation_id` trên OpenAPI. Xem [MCP.md](MCP.md).

---

## Lỗi thường gặp (phía BE caller)

| `detail` / status | Nguyên nhân | Xử lý |
|-------------------|-------------|-------|
| `file_id already exists` | Gửi lại cùng `file_id` | `retry: true` hoặc DELETE trước |
| `Invalid partner_id` / `file_id` | Ký tự `/`, `..` | Sanitize phía caller |
| 413 | File quá lớn | Chia nhỏ hoặc tăng `MAX_FILE_BYTES` |
| 400 catalog parse failed | Sai format input | Kiểm tra schema module (`knowledge.md`) |

---

## Thêm module mới cho BE gọi

Follow [ADD_NEW_MODULE.md](ADD_NEW_MODULE.md) — sau khi merge, BE chỉ cần biết thêm path `/jobs/<tên_mới>` và `partner_code` trong registry.
