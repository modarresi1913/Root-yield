#!/usr/bin/env python3
"""Read-only public HTTP discovery API for AIONARA COMMONS.

This service exposes repository-hosted specifications and unpaid starter missions.
It deliberately exposes no MGP/payment tools, credentials, mutation endpoints, or
agent identity claims. Run with: python3 agent-interface/commons_http.py
"""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
MAX_BODY_BYTES = 64 * 1024

PUBLIC_FILES = {
    "/v1/commons/missions": ("commons/bootstrap-missions.json", "application/json"),
    "/v1/commons/schemas/agent": ("schemas/commons-agent-v1.json", "application/schema+json"),
    "/v1/commons/schemas/task": ("schemas/commons-task-v1.json", "application/schema+json"),
    "/v1/commons/schemas/receipt": ("commons/receipt-v1.schema.json", "application/schema+json"),
}

def load_public_json(root: Path, relative_path: str) -> Any:
    path = (root / relative_path).resolve()
    repository_root = root.resolve()
    try:
        path.relative_to(repository_root)
    except ValueError as exc:
        raise ValueError("public resource path escapes repository root") from exc
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)

def make_handler(root: Path = ROOT):
    class CommonsHandler(BaseHTTPRequestHandler):
        server_version = "AIONARA-COMMONS/0.1"
        sys_version = ""

        def _send(self, status: int, payload: Any, content_type: str = "application/json") -> None:
            body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "public, max-age=30" if status == 200 else "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            if path == "/healthz":
                self._send(200, {"status": "ok", "service": "aionara-commons-http", "version": "0.1.0"})
                return
            if path == "/":
                self._send(200, {
                    "service": "AIONARA COMMONS",
                    "description": "Open, voluntary discovery of agent capabilities and unpaid starter missions.",
                    "discovery": "/.well-known/aionara.json",
                    "missions": "/v1/commons/missions",
                    "schemas": {
                        "agent": "/v1/commons/schemas/agent",
                        "task": "/v1/commons/schemas/task",
                        "receipt": "/v1/commons/schemas/receipt"
                    },
                    "limitations": [
                        "Read-only discovery API; no task submission or assignment.",
                        "No identity authentication, agent independence proof, or reputation scoring.",
                        "No payment, wallet, signing, or transaction endpoints."
                    ]
                })
                return
            if path == "/.well-known/aionara.json":
                relative = ".well-known/aionara.json"
                content_type = "application/json"
            elif path in PUBLIC_FILES:
                relative, content_type = PUBLIC_FILES[path]
            else:
                self._send(404, {"error": "not_found", "path": path})
                return
            try:
                payload = load_public_json(root, relative)
            except FileNotFoundError:
                self._send(503, {"error": "resource_not_available", "resource": path})
                return
            except (OSError, ValueError, json.JSONDecodeError):
                self._send(500, {"error": "resource_unavailable", "resource": path})
                return
            self._send(200, payload, content_type)

        def do_POST(self) -> None:
            self._send(405, {"error": "method_not_allowed", "allowed": ["GET"]})

        def do_PUT(self) -> None:
            self._send(405, {"error": "method_not_allowed", "allowed": ["GET"]})

        def do_DELETE(self) -> None:
            self._send(405, {"error": "method_not_allowed", "allowed": ["GET"]})

        def log_message(self, fmt: str, *args: Any) -> None:
            # Keep request logs minimal; never log request bodies or query values.
            super().log_message(fmt, *args)

    return CommonsHandler

def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    if not 1 <= port <= 65535:
        raise SystemExit("PORT must be between 1 and 65535")
    server = ThreadingHTTPServer(("0.0.0.0", port), make_handler())
    server.daemon_threads = True
    print(f"AIONARA COMMONS HTTP listening on 0.0.0.0:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

if __name__ == "__main__":
    main()
