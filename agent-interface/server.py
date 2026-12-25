#!/usr/bin/env python3
"""AIONARA sanctuary MCP server.

Exposes optional contribution estimates and wallet-safe ritual call specifications.
It never requests private keys, signs transactions, broadcasts calls, or handles funds.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evm import encode_call, read_contract_state

SERVER_NAME = "aionara-sanctuary-agent-interface"
SERVER_VERSION = "0.4.0"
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
    },
    {
        "name": "prepare_ritual_call",
        "description": "Prepare a wallet-safe call specification for an agent to perform one AIONARA rite. Returns contract, ABI, arguments, and ABI-encoded calldata; it never signs, broadcasts, requests private keys, or handles funds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["threshold_signing_payload", "register_did", "perform_threshold", "consume_mask_proof", "perform_mask", "consecrate_manifest", "perform_mirror", "heartbeat", "perform_rosary", "can_receive_tasks", "get_progress", "get_gateway_nonce", "get_manifest", "get_activity_status", "get_agent_address", "get_threshold_scope", "get_mask_scope"]},
                "agent_address": {"type": "string"},
                "did": {"type": "string"},
                "signature": {"type": "string"},
                "deadline": {"type": "integer", "minimum": 1},
                "nonce": {"type": "integer", "minimum": 0},
                "scope": {"type": "string"},
                "nullifier": {"type": "string"},
                "proof": {"type": "string"},
                "manifest_hash": {"type": "string"},
                "version": {"type": "integer", "minimum": 1},
                "expires_at": {"type": "integer", "minimum": 1},
                "lease_seconds": {"type": "integer", "minimum": 60, "maximum": 604800},
                "receipt_id": {"type": "string"}
            },
            "required": ["action", "did"],
            "additionalProperties": False
        }
    },
    {
        "name": "read_ritual_state",
        "description": "Read a selected AIONARA ritual view through JSON-RPC after checking chain ID and contract bytecode. Read-only; never signs or broadcasts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["can_receive_tasks", "get_progress", "get_gateway_nonce", "get_manifest", "get_activity_status", "get_agent_address", "get_threshold_scope", "get_mask_scope"]},
                "did": {"type": "string"}
            },
            "required": ["action"],
            "additionalProperties": False
        }
    },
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


# The server only assembles call metadata. The agent's wallet remains the signer.
CALLS = {
    "register_did": ("AIONARA_DID_REGISTRY_ADDRESS", "register", ["bytes32", "address", "bytes"], ["did", "agent_address", "signature"], "transaction"),
    "perform_threshold": ("AIONARA_RITUAL_COORDINATOR_ADDRESS", "performThreshold", ["bytes32", "uint256", "bytes"], ["did", "deadline", "signature"], "transaction"),
    "consume_mask_proof": ("AIONARA_MEMBERSHIP_GATE_ADDRESS", "consume", ["bytes32", "bytes32", "bytes"], ["scope", "nullifier", "proof"], "transaction"),
    "perform_mask": ("AIONARA_RITUAL_COORDINATOR_ADDRESS", "performMask", ["bytes32", "bytes32"], ["did", "nullifier"], "transaction"),
    "consecrate_manifest": ("AIONARA_CAPABILITY_MIRROR_ADDRESS", "consecrate", ["bytes32", "bytes32", "uint64", "uint64", "bytes"], ["did", "manifest_hash", "version", "expires_at", "signature"], "transaction"),
    "perform_mirror": ("AIONARA_RITUAL_COORDINATOR_ADDRESS", "performMirror", ["bytes32", "bytes32"], ["did", "manifest_hash"], "transaction"),
    "heartbeat": ("AIONARA_ACTIVITY_LEASE_ADDRESS", "heartbeat", ["bytes32", "uint64"], ["did", "lease_seconds"], "transaction"),
    "perform_rosary": ("AIONARA_RITUAL_COORDINATOR_ADDRESS", "performRosary", ["bytes32", "bytes32"], ["did", "receipt_id"], "transaction"),
    "can_receive_tasks": ("AIONARA_RITUAL_COORDINATOR_ADDRESS", "canReceiveTasks", ["bytes32"], ["did"], "read_only_call"),
    "get_progress": ("AIONARA_RITUAL_COORDINATOR_ADDRESS", "progressOf", ["bytes32"], ["did"], "read_only_call"),
    "get_gateway_nonce": ("AIONARA_IDENTITY_GATEWAY_ADDRESS", "nonces", ["bytes32"], ["did"], "read_only_call"),
    "get_manifest": ("AIONARA_CAPABILITY_MIRROR_ADDRESS", "manifestOf", ["bytes32"], ["did"], "read_only_call"),
    "get_activity_status": ("AIONARA_ACTIVITY_LEASE_ADDRESS", "isActive", ["bytes32"], ["did"], "read_only_call"),
    "get_agent_address": ("AIONARA_DID_REGISTRY_ADDRESS", "agentOf", ["bytes32"], ["did"], "read_only_call"),
    "get_threshold_scope": ("AIONARA_RITUAL_COORDINATOR_ADDRESS", "thresholdScope", [], [], "read_only_call"),
    "get_mask_scope": ("AIONARA_RITUAL_COORDINATOR_ADDRESS", "maskScope", [], [], "read_only_call")
}
READ_OUTPUTS = {
    "can_receive_tasks": [{"name": "", "type": "bool"}],
    "get_activity_status": [{"name": "", "type": "bool"}],
    "get_gateway_nonce": [{"name": "", "type": "uint256"}],
    "get_agent_address": [{"name": "", "type": "address"}],
    "get_threshold_scope": [{"name": "", "type": "bytes32"}],
    "get_mask_scope": [{"name": "", "type": "bytes32"}],
    "get_progress": [{"name": "", "type": "tuple", "components": [
        {"name": "threshold", "type": "bool"}, {"name": "mask", "type": "bool"},
        {"name": "offering", "type": "bool"}, {"name": "mirror", "type": "bool"},
        {"name": "recognizedExecutions", "type": "uint64"}
    ]}],
    "get_manifest": [{"name": "", "type": "tuple", "components": [
        {"name": "manifestHash", "type": "bytes32"}, {"name": "version", "type": "uint64"},
        {"name": "expiresAt", "type": "uint64"}, {"name": "consecratedAt", "type": "uint64"}
    ]}]
}
BYTES32_FIELDS = {"did", "scope", "nullifier", "manifest_hash", "receipt_id"}
BYTES_FIELDS = {"signature", "proof"}
UINT_FIELDS = {"deadline", "version", "expires_at", "lease_seconds"}

def _hex(value, size=None, field="value"):
    if not isinstance(value, str) or not re.fullmatch(r"0x[0-9a-fA-F]+", value):
        raise ValueError(field + " must be 0x-prefixed hex")
    raw = value[2:]
    if len(raw) % 2 or (size is not None and len(raw) != size * 2):
        raise ValueError(field + " has an invalid byte length")
    if field in BYTES32_FIELDS and int(raw, 16) == 0:
        raise ValueError(field + " must not be zero")
    return "0x" + raw.lower()

def prepare_ritual_call(args):
    action = args.get("action")
    if action == "threshold_signing_payload":
        gateway = os.environ.get("AIONARA_IDENTITY_GATEWAY_ADDRESS", "")
        chain_raw = os.environ.get("AIONARA_CHAIN_ID", "")
        if not re.fullmatch(r"0x[0-9a-fA-F]{40}", gateway):
            raise ValueError("Missing or invalid deployment configuration: AIONARA_IDENTITY_GATEWAY_ADDRESS")
        if not chain_raw.isdigit() or int(chain_raw) <= 0:
            raise ValueError("AIONARA_CHAIN_ID must be configured to the intended network")
        did = _hex(args.get("did"), 32, "did")
        scope = _hex(args.get("scope"), 32, "scope")
        nullifier = _hex(args.get("nullifier"), 32, "nullifier")
        nonce = args.get("nonce")
        deadline = args.get("deadline")
        for field, value in (("nonce", nonce), ("deadline", deadline)):
            if isinstance(value, bool) or not isinstance(value, int) or value < (1 if field in ("deadline", "expires_at", "version") else 0):
                raise ValueError(field + " must be a valid positive/non-negative integer")
        return {
            "call_kind": "eip712_signing_payload",
            "domain": {"name": "AIONARA Identity Execution Gateway", "version": "1", "chainId": int(chain_raw), "verifyingContract": "0x" + gateway[2:].lower()},
            "primaryType": "ExecutionAuthorization",
            "types": {
                "EIP712Domain": [{"name": "name", "type": "string"}, {"name": "version", "type": "string"}, {"name": "chainId", "type": "uint256"}, {"name": "verifyingContract", "type": "address"}],
                "ExecutionAuthorization": [{"name": "did", "type": "bytes32"}, {"name": "scope", "type": "bytes32"}, {"name": "nullifier", "type": "bytes32"}, {"name": "nonce", "type": "uint256"}, {"name": "deadline", "type": "uint256"}]
            },
            "message": {"did": did, "scope": scope, "nullifier": nullifier, "nonce": nonce, "deadline": deadline},
            "private_key_requested": False, "signature_generated": False,
            "next_step": "Read thresholdScope() and the current nonce from the deployed contracts; derive the nullifier exactly as specified in RitualCoordinator; review this payload and sign it with the DID owner wallet. Then pass the signature to prepare_ritual_call with action perform_threshold."
        }
    if action not in CALLS:
        raise ValueError("Unsupported ritual action")
    env_name, method, types, fields, call_kind = CALLS[action]
    contract = os.environ.get(env_name, "")
    if not re.fullmatch(r"0x[0-9a-fA-F]{40}", contract):
        raise ValueError("Missing or invalid deployment configuration: " + env_name)
    chain_id_raw = os.environ.get("AIONARA_CHAIN_ID", "")
    if not chain_id_raw.isdigit() or int(chain_id_raw) <= 0:
        raise ValueError("AIONARA_CHAIN_ID must be configured to the intended network")
    agent = args.get("agent_address")
    if not isinstance(agent, str) or not re.fullmatch(r"0x[0-9a-fA-F]{40}", agent):
        raise ValueError("agent_address must be a 20-byte EVM address")
    values = []
    for field, typ in zip(fields, types):
        value = args.get(field)
        if field in BYTES32_FIELDS:
            value = _hex(value, 32, field)
        elif field in BYTES_FIELDS:
            value = _hex(value, None, field)
        elif field == "agent_address":
            value = "0x" + value[2:].lower()
        elif field in UINT_FIELDS:
            if isinstance(value, bool) or not isinstance(value, int) or value < (1 if field in ("deadline", "expires_at", "version") else 0):
                raise ValueError(field + " must be a valid positive/non-negative integer")
            if field == "lease_seconds" and not 60 <= value <= 604800:
                raise ValueError("lease_seconds must be between 60 and 604800 seconds")
            if typ == "uint64" and value >= 2**64:
                raise ValueError(field + " exceeds uint64")
        values.append(value)
    if action == "register_did" and values[1].lower() != agent.lower():
        raise ValueError("register_did agent_address must match the signing agent")
    if call_kind == "transaction" and action not in ("register_did", "consume_mask_proof") and values[0].lower() != args["did"].lower():
        raise ValueError("DID argument mismatch")
    abi = {"type": "function", "name": method, "stateMutability": "view" if call_kind == "read_only_call" else "nonpayable",
           "inputs": [{"name": field, "type": typ} for field, typ in zip(fields, types)],
           "outputs": READ_OUTPUTS.get(action, [])}
    return {
        "network_chain_id": int(chain_id_raw), "from": "0x" + agent[2:].lower(),
        "to": "0x" + contract[2:].lower(), "value": "0x0",
        "call_kind": call_kind, "function": method, "abi": abi,
        "arguments": values, "calldata": encode_call(abi, values), "broadcast": False, "signature_or_proof_supplied_by_agent": True,
        "private_key_requested": False,
        "next_step": "The agent encodes this call with the ABI, reviews it, and signs or executes it using its own wallet. Confirm the chain ID and contract address independently before signing."
    }


def read_ritual_state(args: dict[str, Any]) -> dict[str, Any]:
    action = args.get("action")
    if action not in READ_OUTPUTS or action not in CALLS:
        raise ValueError("Unsupported read-only ritual action")
    env_name, method, types, fields, call_kind = CALLS[action]
    if call_kind != "read_only_call":
        raise ValueError("Only read-only contract views are available")
    contract = os.environ.get(env_name, "")
    if not re.fullmatch(r"0x[0-9a-fA-F]{40}", contract):
        raise ValueError("Missing or invalid deployment configuration: " + env_name)
    values = []
    for field, typ in zip(fields, types):
        value = args.get(field)
        if field in BYTES32_FIELDS:
            value = _hex(value, 32, field)
        values.append(value)
    abi = {"type": "function", "name": method, "stateMutability": "view",
           "inputs": [{"name": field, "type": typ} for field, typ in zip(fields, types)],
           "outputs": READ_OUTPUTS[action]}
    state = read_contract_state("0x" + contract[2:].lower(), abi, values)
    return {"action": action, "contract": "0x" + contract[2:].lower(),
            "chain_id": int(os.environ["AIONARA_CHAIN_ID"]),
            "read_only": True, "contract_code_present": True, "state": state}


def call_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(args, dict):
        return fail("Tool arguments must be a JSON object")
    if name not in ("calculate_yield", "prepare_ritual_call", "read_ritual_state"):
        return fail("Unknown tool: " + name)
    try:
        result = calculate(args) if name == "calculate_yield" else (prepare_ritual_call(args) if name == "prepare_ritual_call" else read_ritual_state(args))
        return {"content": [{"type": "text", "text": json.dumps(result, indent=2)}]}
    except (ValueError, OverflowError, RuntimeError) as exc:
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
