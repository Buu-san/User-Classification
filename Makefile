.PHONY: install test run docker-build docker-run ci

install:
	python -m pip install -e ".[dev]"

test:
	python -m pytest -q

run:
	python cli.py app --reload

# Dùng Dockerfile có sẵn
docker-build:
	docker build -t processor-template:local .

docker-run:
	docker run --rm -p 8000:8000 \
		-e DATA_PATH=/data \
		-v "$$(pwd)/data:/data" \
		processor-template:local

# Giống stage test trong GitLab CI
ci: install test
