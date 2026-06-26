# GitLab CI / Deploy — cho team BE

Repo đã có sẵn **`Dockerfile`** — CI chỉ build & push image đó. Không cần viết Dockerfile mới khi thêm module (chỉ `pip install .` lại trong image).

## Pipeline (`.gitlab-ci.yml`)

```
MR / push branch
      │
      ▼
  ┌────────┐
  │  test  │  pytest (python:3.11)
  └────┬───┘
       │ develop / main
       ▼
  ┌────────┐
  │  push  │  docker buildx → GitLab Container Registry
  └────┬───┘
       │ (tuỳ chọn) uncomment deploy
       ▼
  ┌────────┐
  │ deploy │  cập nhật Helm values — giống processor-v2
  └────────┘
```

### Stage `test`

Chạy trên **mọi branch** và **merge request**:

```bash
pip install -e ".[dev]"
pytest -q
```

Local tương đương:

```bash
make ci
# hoặc
make install && make test
```

### Stage `push` (build image)

- Branch **`develop`** → job `build-dev`
- Branch **`main`** → job `build-main`
- Image tag: `$CI_REGISTRY_IMAGE/$CI_PROJECT_NAME:$CI_COMMIT_SHORT_SHA-$CI_COMMIT_REF_NAME`

**Fork service mới:** sửa biến `CI_PROJECT_NAME` trong `.gitlab-ci.yml` (vd `processor-invoice`).

Build local (không cần GitLab):

```bash
make docker-build
make docker-run
# → http://localhost:8000/health
```

### Stage `deploy` (tuỳ chọn)

Block deploy trong `.gitlab-ci.yml` đang **comment** — copy pattern từ:

- `cip/next/processor-v2/.gitlab-ci.yml`
- `cip/backend/processor/.gitlab-ci.yml`

Set GitLab CI/CD variables (Settings → CI/CD → Variables):

| Variable | Mô tả |
|----------|-------|
| `GIT_DEPLOY_TOKEN` | Token push Helm repo (masked) |
| `HELM_REPO_URL` | VD `gitlab.com/org/ops/aip-apps.git` |
| `VALUES_DIR` | Thư mục values trong repo Helm |
| `PREFIX_VALUES_FILE` | Prefix file values (`next-`, `cip-`, ...) |

Uncomment job `deploy-dev` và chỉnh `VALUES_DIR` / tên file values cho service mới.

---

## Dockerfile (đã có)

```dockerfile
# Build
docker build -t processor-template:local .

# Run
docker run -p 8000:8000 \
  -e DATA_PATH=/data \
  -v /path/to/data:/data \
  processor-template:local
```

Runtime env (inject từ Helm/K8s):

| Biến | Mặc định | Ghi chú |
|------|----------|---------|
| `PORT` | `8000` | `cli.py` đọc tự động |
| `HOST` | `0.0.0.0` | |
| `WORKERS` | `1` | |
| `DATA_PATH` | `./data` | **Mount volume** khi deploy |

Healthcheck trong image: `GET /health` (Docker/K8s liveness).

---

## Checklist khi tạo repo mới từ template

1. Push lên GitLab, bật **Container Registry**
2. Đổi `CI_PROJECT_NAME` trong `.gitlab-ci.yml`
3. MR → pipeline chạy `test`
4. Merge `develop` → `build-dev` push image
5. Tạo file Helm values cho service (copy từ `processor-v2`)
6. Uncomment `deploy-dev`, set CI variables
7. Document URL nội bộ cho BE caller → [BE_INTEGRATION.md](BE_INTEGRATION.md)

---

## Troubleshooting CI

| Lỗi | Cách xử lý |
|-----|------------|
| `docker: command not found` trong build | Runner phải có `docker:dind` (đã khai báo `services`) |
| `pytest` fail trên CI, pass local | Đồng bộ Python 3.11, chạy `make ci` |
| Registry push 403 | Bật Container Registry + quyền `gitlab-ci-token` |
| Container start nhưng job lỗi | Mount `DATA_PATH`, kiểm tra `GET /ready` |
