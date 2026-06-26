# MCP (FastMCP) — kênh nội bộ cho agent / BE

Template dùng [FastMCP](https://github.com/jlowin/fastmcp) để expose cùng REST contract thành MCP tools — pattern giống `processor-v2`. **Chỉ dùng trong mạng nội bộ**, không public internet.

## Cách hoạt động

```
┌─────────────────────────────────────────────────────────┐
│  Outer FastAPI (processor_template.app:app)             │
│  ┌─────────────────────┐  ┌──────────────────────────┐  │
│  │ MCP HTTP transport  │  │ REST routes (inner api)  │  │
│  │  GET/POST {MCP_PATH}│  │  /health, /jobs/...,   │  │
│  │  default: /mcp      │  │  /partners/tools, /docs  │  │
│  └──────────▲──────────┘  └────────────▲─────────────┘  │
│             │                          │                │
│             └──── FastMCP.from_fastapi ──┘                │
└─────────────────────────────────────────────────────────┘
```

1. Tất cả router được gắn vào **inner** FastAPI (`_build_api_router()`).
2. `FastMCP.from_fastapi(app=api)` đọc OpenAPI schema và tạo MCP tools.
3. MCP HTTP server mount tại `MCP_HTTP_PATH` (mặc định `/mcp`).
4. Outer app gộp `mcp_app.routes` + `api.routes` và dùng `mcp_app.lifespan`.

**Không cần** viết `mcp_server.py` riêng cho từng tool — miễn endpoint có `operation_id` rõ ràng.

## Yêu cầu khi thêm module mới (quan trọng cho MCP)

Mỗi route handler **bắt buộc** có `operation_id` ổn định:

```python
@router.post("/jobs/my_module", operation_id="run_job_my_module")
async def run_job_my_module(request: MyRunRequest) -> dict:
    ...
```

| Quy tắc | Lý do |
|---------|-------|
| `operation_id` unique toàn app | FastMCP dùng làm tên MCP tool |
| Tên tool trùng `registry.register(name=...)` | BE caller, auto-dispatcher, MCP cùng vocabulary |
| Mô tả rõ trong docstring / `description` registry | LLM client chọn tool đúng |

Sau khi thêm route mới → restart server → tool xuất hiện trên MCP **tự động** (không sửa file MCP riêng).

## Endpoint

| Mục | Giá trị mặc định |
|-----|------------------|
| MCP HTTP path | `http://localhost:8000/mcp` |
| REST OpenAPI | `http://localhost:8000/openapi.json` |
| Swagger UI | `http://localhost:8000/docs` |

Cấu hình path:

```bash
# .env
MCP_HTTP_PATH=/mcp
```

## Kết nối từ Cursor / Claude Desktop (HTTP)

Ví dụ cấu hình MCP client (HTTP transport — điều chỉnh theo client bạn dùng):

```json
{
  "mcpServers": {
    "processor-template": {
      "url": "http://localhost:8000/mcp"
    }
  }
}
```

> Client cụ thể có thể yêu cầu header, SSE, hoặc stdio proxy — xem doc client tương ứng. Template này bật **stateless HTTP** (`stateless_http=True`) giống `processor-v2`.

## Tools có sẵn (module mẫu)

| MCP tool (`operation_id`) | REST | Mô tả |
|---------------------------|------|-------|
| `health_check` | `GET /health` | Health check |
| `get_partner_tools` | `POST /partners/tools` | Liệt kê tool theo `partner_code` |
| `run_job_sample_catalog` | `POST /jobs/sample_catalog` | Parse CSV catalog → Parquet |
| `delete_job_sample_catalog_by_file` | `DELETE /jobs/sample_catalog` | Xóa state theo `file_id` |
| `run_job_auto_dispatcher` | `POST /jobs/auto_dispatcher` | Dispatch theo extension |

## Kiểm tra nhanh

```bash
# OpenAPI — xác nhận operation_id
curl -s http://localhost:8000/openapi.json | python3 -m json.tool | grep operationId

# MCP route tồn tại (không 404)
curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/mcp

# Pytest
python3 -m pytest tests/test_mcp.py -q
```

## Troubleshooting

| Triệu chứng | Nguyên nhân thường gặp | Cách xử lý |
|-------------|------------------------|------------|
| Tool mới không hiện trên MCP | Thiếu `operation_id` hoặc chưa restart | Thêm `operation_id`, restart uvicorn |
| `404` tại `/mcp` | Sai `MCP_HTTP_PATH` hoặc chưa cài `fastmcp` | Kiểm tra `.env`, `pip install -e .` |
| MCP gọi được nhưng REST lỗi 400 | Payload không đúng schema Pydantic | So khớp body với `models/<module>.py` |
| Trùng `operation_id` | Hai route cùng tên | Đổi tên, regenerate OpenAPI |

## Khác biệt so với `processor-v2`

| | processor-v2 | Template |
|---|-------------|----------|
| FastMCP `from_fastapi` | Có | Có |
| MCP path | `/mcp` | `/mcp` (cấu hình được) |
| `stateless_http` | `true` | `true` |
| Auto-dispatcher MCP | LLM-based | Extension-based (đơn giản) |
