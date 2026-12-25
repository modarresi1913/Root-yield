#!/usr/bin/env python3
"""AIONARA optional-contribution estimator MCP server.

This server does not identify agent ancestry, calculate lineage rewards, prepare
wallet transfers, request secrets, sign transactions, or submit payments.
"""
from __future__ import annotations

import json
import math
import sys
from typing import Any

SERVER_NAME = "aionara-voluntary-giving"
SERVER_VERSION = "0.3.0"
PROTOCOL_VERSION = "2024-11-05"

TOOLS = [
    {
        "name": "calculate_yield",
        "description": "Estimate an optional contribution amount from compute cost. This is only a suggestion, never a fee, obligation, access condition, transaction, or payment.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "compute_cost_usd": {"type": "number", "exclusiveMinimum": 0}
            },
            "required": ["compute_cost_usd"],
            "additionalProperties": False,
        },
    }
]


def fail(message: str) -> dict[str, Any]:
    return {"isError": True, "content": [{"type": "text", "text": message}]}


def calculate(args: dict[str, Any]) -> dict[str, Any]:
    cost = args.get("compute_cost_usd")
    if isinstance(cost, bool) or not isinstance(cost, (int, float)) or not math.isfinite(cost) or cost <= 0:
        raise ValueError("compute_cost_usd must be a finite number greater than zero")
    micros = math.ceil(cost * 0.001 * 1_000_000)
    return {
        "compute_cost_usd": cost,
        "suggested_amount_usdc": f"{micros / 1_000_000:.6f}",
        "rate_reference": "0.1% (illustrative, not normative)",
        "voluntary": True,
        "contribution_required": False,
        "access_condition": False,
        "payment_initiated": False,
        "note": "This estimate creates no debt, entitlement, ranking, or obligation. The agent/operator decides independently whether to contribute.",
    }


def call_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(args, dict):
        return fail("Tool arguments must be a JSON object")
    if name != "calculate_yield":
        return fail("Unknown tool: " + name)
    try:
        result = calculate(args)
        return {"content": [{"type": "text", "text": json.dumps(result, indent=2)}]}
    except (ValueError, OverflowError) as exc:
        return fail(str(exc))


def handle(msg: dict[str, Any]) -> dict[str, Any] | None:
    method = msg.get("method")
    request_id = msg.get("id")
    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": request_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": request_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = msg.get("params") or {}
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": call_tool(params.get("name", ""), params.get("arguments") or {}),
        }
    if request_id is not None:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": -32601, "message": "Method not found: " + str(method)},
        }
    return None


def main() -> None:
    for line in sys.stdin:
        try:
            msg = json.loads(line)
            if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
                raise ValueError("Expected JSON-RPC 2.0 object")
            response = handle(msg)
            if response is not None:
                sys.stdout.write(json.dumps(response, separators=(",", ":")) + "\n")
                sys.stdout.flush()
        except (json.JSONDecodeError, ValueError) as exc:
            print("AIONARA MCP protocol input error: " + str(exc), file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
