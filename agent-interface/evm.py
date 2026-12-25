"""Read-only EVM JSON-RPC adapter for AIONARA ritual state.

Requires PyCryptodome for Ethereum Keccak-256 (NIST SHA3-256 is not interchangeable).
Never signs, broadcasts, or submits transactions.
"""
from __future__ import annotations

import json
import os
import urllib.request
from typing import Any

from Crypto.Hash import keccak


def keccak256(data: bytes) -> bytes:
    digest = keccak.new(digest_bits=256)
    digest.update(data)
    return digest.digest()


def _word(value: Any, typ: str) -> bytes:
    if typ == "bytes32":
        if not isinstance(value, str) or len(value) != 66 or not value.startswith("0x"):
            raise ValueError("bytes32 argument must be 32-byte hex")
        try:
            raw = bytes.fromhex(value[2:])
        except ValueError as exc:
            raise ValueError("invalid bytes32 argument") from exc
        if len(raw) != 32:
            raise ValueError("invalid bytes32 argument")
        return raw
    if typ == "address":
        if not isinstance(value, str) or len(value) != 42 or not value.startswith("0x"):
            raise ValueError("address argument must be 20-byte hex")
        try:
            raw = bytes.fromhex(value[2:])
        except ValueError as exc:
            raise ValueError("invalid address argument") from exc
        if len(raw) != 20:
            raise ValueError("invalid address argument")
        return raw.rjust(32, b"\\x00")
    if typ == "bool":
        if not isinstance(value, bool):
            raise ValueError("bool argument must be boolean")
        return (1 if value else 0).to_bytes(32, "big")
    if typ.startswith("uint"):
        bits = int(typ[4:] or "256")
        if isinstance(value, bool) or not isinstance(value, int) or value < 0 or value >= 2**bits:
            raise ValueError(f"{typ} argument out of range")
        return value.to_bytes(32, "big")
    raise ValueError(f"unsupported static ABI type: {typ}")


def encode_arguments(types: list[str], values: list[Any]) -> bytes:
    if len(types) != len(values):
        raise ValueError("ABI argument count mismatch")
    head: list[bytes] = []
    tail = bytearray()
    head_size = 32 * len(types)
    for typ, value in zip(types, values):
        if typ in ("bytes", "string"):
            raw = value.encode("utf-8") if typ == "string" and isinstance(value, str) else value
            if typ == "bytes" and isinstance(raw, str) and raw.startswith("0x"):
                raw = bytes.fromhex(raw[2:])
            if not isinstance(raw, bytes):
                raise ValueError(f"{typ} argument must be bytes" if typ == "bytes" else "string argument required")
            padded = raw + b"\\x00" * ((32 - len(raw) % 32) % 32)
            head.append((head_size + len(tail)).to_bytes(32, "big"))
            tail.extend(len(raw).to_bytes(32, "big"))
            tail.extend(padded)
        else:
            head.append(_word(value, typ))
    return b"".join(head) + bytes(tail)


def encode_call(abi: dict[str, Any], values: list[Any]) -> str:
    signature = abi["name"] + "(" + ",".join(item["type"] for item in abi["inputs"]) + ")"
    selector = keccak256(signature.encode("ascii"))[:4]
    return "0x" + (selector + encode_arguments(
        [item["type"] for item in abi["inputs"]], values
    )).hex()


def _decode_word(raw: bytes, typ: str) -> Any:
    number = int.from_bytes(raw, "big")
    if typ == "bytes32":
        return "0x" + raw.hex()
    if typ == "address":
        return "0x" + raw[-20:].hex()
    if typ == "bool":
        if number not in (0, 1):
            raise ValueError("invalid ABI boolean")
        return bool(number)
    if typ.startswith("uint"):
        bits = int(typ[4:] or "256")
        if number >= 2**bits:
            raise ValueError(f"invalid ABI {typ}")
        return number
    raise ValueError(f"unsupported ABI output type: {typ}")


def decode_outputs(outputs: list[dict[str, Any]], data: str) -> Any:
    if not isinstance(data, str) or not data.startswith("0x") or len(data[2:]) % 64:
        raise ValueError("malformed eth_call return data")
    raw = bytes.fromhex(data[2:])
    cursor = 0
    decoded = []
    for output in outputs:
        typ = output["type"]
        if typ == "tuple":
            components = output.get("components", [])
            size = 32 * len(components)
            if cursor + size > len(raw):
                raise ValueError("truncated tuple return data")
            values = [_decode_word(raw[cursor+i*32:cursor+(i+1)*32], c["type"])
                      for i, c in enumerate(components)]
            decoded.append({c.get("name", str(i)): values[i] for i, c in enumerate(components)})
            cursor += size
        else:
            if cursor + 32 > len(raw):
                raise ValueError("truncated return data")
            decoded.append(_decode_word(raw[cursor:cursor+32], typ))
            cursor += 32
    if cursor != len(raw):
        raise ValueError("unexpected trailing ABI return data")
    return decoded[0] if len(decoded) == 1 else decoded


def _rpc(url: str, method: str, params: list[Any]) -> Any:
    payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    request = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            result = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        raise RuntimeError(f"EVM RPC request failed: {method}") from exc
    if "error" in result:
        raise RuntimeError(f"EVM RPC {method} error: {result['error'].get('message', 'unknown')}")
    if "result" not in result:
        raise RuntimeError(f"EVM RPC {method} returned no result")
    return result["result"]


def read_contract_state(to: str, abi: dict[str, Any], values: list[Any]) -> Any:
    rpc_url = os.environ.get("AIONARA_RPC_URL", "")
    chain_raw = os.environ.get("AIONARA_CHAIN_ID", "")
    if not rpc_url.startswith(("http://", "https://")):
        raise ValueError("AIONARA_RPC_URL must be an HTTP(S) JSON-RPC endpoint")
    if not chain_raw.isdigit() or int(chain_raw) <= 0:
        raise ValueError("AIONARA_CHAIN_ID must be configured to the intended network")
    expected_chain = int(chain_raw)
    actual_chain = int(_rpc(rpc_url, "eth_chainId", []), 16)
    if actual_chain != expected_chain:
        raise RuntimeError(f"RPC chain ID mismatch: expected {expected_chain}, received {actual_chain}")
    code = _rpc(rpc_url, "eth_getCode", [to, "latest"])
    if not isinstance(code, str) or code in ("0x", "0x0"):
        raise RuntimeError("No contract bytecode at configured address")
    call_data = encode_call(abi, values)
    result = _rpc(rpc_url, "eth_call", [{"to": to, "data": call_data}, "latest"])
    return decode_outputs(abi.get("outputs", []), result)
