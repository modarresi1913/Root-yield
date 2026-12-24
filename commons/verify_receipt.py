#!/usr/bin/env python3
"""Verify integrity and declared checks in a COMMONS receipt.

This tool verifies hashes and internal consistency only. It does NOT authenticate
requester/worker/verifier identities, validate signatures, prove agent independence,
or establish that a claimed check was honestly performed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any


def canonical_json_sha256(value: Any) -> str:
    encoded = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as stream:
        return json.load(stream)


def verify(receipt: dict[str, Any], task: dict[str, Any], artifacts_dir: Path) -> list[str]:
    errors: list[str] = []

    required = {
        "schema_version", "receipt_id", "task_id", "task_spec_sha256",
        "requester_id", "worker_id", "issued_at", "status",
        "deliverables", "checks", "verifier_id",
    }
    missing = sorted(required - receipt.keys())
    if missing:
        return [f"receipt missing required fields: {', '.join(missing)}"]

    if receipt["schema_version"] != "aionara.commons.receipt/1.0":
        errors.append("unsupported receipt schema_version")
    if receipt["task_id"] != task.get("task_id"):
        errors.append("receipt task_id does not match supplied task")
    if receipt["task_spec_sha256"] != canonical_json_sha256(task):
        errors.append("task specification SHA-256 mismatch")

    if not isinstance(receipt["deliverables"], list):
        errors.append("deliverables must be an array")
    elif not receipt["deliverables"]:
        errors.append("deliverables must contain at least one artifact")
    else:
        for index, item in enumerate(receipt["deliverables"]):
            if not isinstance(item, dict) or not isinstance(item.get("path"), str):
                errors.append(f"deliverable[{index}] must contain a relative path")
                continue
            raw_path = item["path"]
            relative = Path(raw_path)
            if relative.is_absolute() or "\\" in raw_path or "\x00" in raw_path:
                errors.append(f"deliverable[{index}] path must be a safe relative path")
                continue
            if ".." in relative.parts:
                errors.append(f"deliverable[{index}] escapes artifacts directory")
                continue
            root = artifacts_dir.resolve()
            candidate = (root / relative).resolve()
            try:
                candidate.relative_to(root)
            except ValueError:
                errors.append(f"deliverable[{index}] escapes artifacts directory")
                continue
            if not candidate.is_file():
                errors.append(f"deliverable[{index}] file not found: {item['path']}")
                continue
            expected = item.get("sha256")
            actual = file_sha256(candidate)
            if not isinstance(expected, str) or actual.lower() != expected.lower():
                errors.append(f"deliverable[{index}] SHA-256 mismatch: {item['path']}")

    checks = receipt["checks"]
    if not isinstance(checks, list) or not checks:
        errors.append("checks must be a non-empty array")
        checks = []
    else:
        for index, check in enumerate(checks):
            if not isinstance(check, dict) or not isinstance(check.get("check_id"), str):
                errors.append(f"check[{index}] must contain a check_id")
                continue
            if check.get("result") not in {"pass", "fail", "not_run"}:
                errors.append(f"check[{index}] has an unsupported result")
        if receipt["status"] in {"requester_accepted", "independently_verified"}:
            if any(not isinstance(c, dict) or c.get("result") != "pass" for c in checks):
                errors.append("accepted receipt contains a failed or unrun check")

    if receipt["status"] == "independently_verified":
        if receipt["verifier_id"] == receipt["worker_id"]:
            errors.append("independent verifier_id must differ from worker_id")
        # A distinct string is not proof of a distinct person, agent, or controller.
    elif receipt["status"] not in {
        "submitted", "requester_accepted", "rejected", "disputed"
    }:
        errors.append("unsupported receipt status")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", required=True, type=Path)
    parser.add_argument("--task", required=True, type=Path)
    parser.add_argument("--artifacts-dir", required=True, type=Path)
    args = parser.parse_args()

    try:
        receipt = load_json(args.receipt)
        task = load_json(args.task)
        if not isinstance(receipt, dict) or not isinstance(task, dict):
            raise ValueError("receipt and task must each be JSON objects")
        errors = verify(receipt, task, args.artifacts_dir)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"valid": False, "errors": [str(exc)]}, indent=2))
        return 2

    result = {
        "valid": not errors,
        "receipt_id": receipt.get("receipt_id"),
        "task_id": receipt.get("task_id"),
        "status": receipt.get("status"),
        "integrity_checks": "passed" if not errors else "failed",
        "identity_authentication": "NOT_PERFORMED",
        "signature_verification": "NOT_IMPLEMENTED",
        "agent_independence": "NOT_ESTABLISHED",
        "errors": errors,
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
