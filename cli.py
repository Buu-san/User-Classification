#!/usr/bin/env python3
"""CLI entrypoint — local dev & Docker (đọc PORT/HOST/WORKERS từ env)."""

import argparse
import os

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(description="Processor Service Template CLI")
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    app_parser = subparsers.add_parser("app", help="Run HTTP API")
    app_parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "8000")))
    app_parser.add_argument("--host", type=str, default=os.getenv("HOST", "0.0.0.0"))
    app_parser.add_argument("--workers", type=int, default=int(os.getenv("WORKERS", "1")))
    app_parser.add_argument("--reload", action="store_true")

    args = vars(parser.parse_args())
    if args.get("command") != "app":
        parser.print_help()
        return

    host = args["host"]
    port = args["port"]
    print(f"REST docs: http://{host}:{port}/docs")
    print(f"MCP HTTP:  http://{host}:{port}/mcp  (override via MCP_HTTP_PATH)")

    uvicorn.run(
        "processor_template.app:app",
        host=host,
        port=port,
        workers=args["workers"],
        reload=args["reload"],
    )


if __name__ == "__main__":
    main()
