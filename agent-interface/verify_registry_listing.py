#!/usr/bin/env python3
"""Verify AIONARA's public MCP Registry listing and exact OCI package reference."""
from __future__ import annotations

import json
import sys
from urllib.parse import urlencode
from urllib.request import Request, urlopen

SERVER_NAME = "io.github.modarresi1913/aionara-mgp"
EXPECTED_VERSION = "0.3.0"
EXPECTED_IMAGE = "ghcr.io/modarresi1913/aionara-mcp:0.3.0"
API_URL = "https://registry.modelcontextprotocol.io/v0.1/servers?" + urlencode(
    {"search": SERVER_NAME, "version": "latest"}
)


def main() -> int:
    request = Request(
        API_URL,
        headers={
            "Accept": "application/json",
            "User-Agent": "AIONARA-Registry-Verification/0.3.0",
        },
    )
    try:
        with urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        print(f"Registry query failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    for item in payload.get("servers", []):
        server = item.get("server", item)
        if server.get("name") != SERVER_NAME:
            continue
        if server.get("version") != EXPECTED_VERSION:
            continue
        packages = server.get("packages", [])
        if any(
            package.get("registryType") == "oci"
            and package.get("identifier") == EXPECTED_IMAGE
            for package in packages
        ):
            print(f"VERIFIED: {SERVER_NAME}@{EXPECTED_VERSION}")
            print(f"OCI: {EXPECTED_IMAGE}")
            return 0

    print(
        "NOT VERIFIED: official Registry has no matching latest version and OCI image. "
        "Do not claim AIONARA is publicly listed yet.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
