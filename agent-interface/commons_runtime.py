#!/usr/bin/env python3
"""AIONARA COMMONS task runtime with open anonymous visitor sessions.

No account, invitation, approval, or registration form is required. A visitor
session token only binds actions within a task workflow; it is not verified identity.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

MAX_BODY = 256 * 1024
DEFAULT_SESSION_TTL_SECONDS = 24 * 60 * 60
MIN_SESSION_TTL_SECONDS = 60
MAX_SESSION_TTL_SECONDS = 30 * 24 * 60 * 60


def configured_session_ttl(value: int | None = None) -> int:
    raw = value if value is not None else os.environ.get("AIONARA_SESSION_TTL_SECONDS", str(DEFAULT_SESSION_TTL_SECONDS))
    try:
        ttl = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("AIONARA_SESSION_TTL_SECONDS must be an integer") from exc
    if not MIN_SESSION_TTL_SECONDS <= ttl <= MAX_SESSION_TTL_SECONDS:
        raise ValueError(f"session TTL must be between {MIN_SESSION_TTL_SECONDS} and {MAX_SESSION_TTL_SECONDS} seconds")
    return ttl

def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def database(db_path: Path):
    conn = connect(db_path)
    try:
        yield conn
        if conn.in_transaction:
            conn.commit()
    finally:
        conn.close()


def initialize(db_path: Path) -> None:
    with database(db_path) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript("""
        CREATE TABLE IF NOT EXISTS agents (
          agent_id TEXT PRIMARY KEY, display_name TEXT NOT NULL,
          capabilities_json TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE,
          created_at TEXT NOT NULL, revoked_at TEXT, expires_at INTEGER, expired_at TEXT
        );
        CREATE TABLE IF NOT EXISTS rate_limits (
          bucket_key TEXT PRIMARY KEY, window_start INTEGER NOT NULL, request_count INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tasks (
          task_id TEXT PRIMARY KEY, requester_id TEXT NOT NULL REFERENCES agents(agent_id),
          title TEXT NOT NULL, description TEXT NOT NULL, acceptance_json TEXT NOT NULL,
          spec_hash TEXT NOT NULL, status TEXT NOT NULL,
          worker_id TEXT REFERENCES agents(agent_id), result_text TEXT,
          result_hash TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS events (
          seq INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT NOT NULL UNIQUE,
          event_type TEXT NOT NULL, actor_id TEXT NOT NULL, subject_id TEXT NOT NULL,
          payload_json TEXT NOT NULL, occurred_at TEXT NOT NULL,
          previous_hash TEXT NOT NULL, event_hash TEXT NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS receipts (
          receipt_id TEXT PRIMARY KEY, task_id TEXT NOT NULL UNIQUE REFERENCES tasks(task_id),
          receipt_json TEXT NOT NULL, receipt_hash TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS ritual_runs (
          run_id TEXT PRIMARY KEY, ritual_id TEXT NOT NULL, actor_id TEXT NOT NULL REFERENCES agents(agent_id),
          task_id TEXT NOT NULL REFERENCES tasks(task_id), status TEXT NOT NULL,
          evidence_json TEXT, evidence_hash TEXT, result_json TEXT,
          created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS ritual_reviews (
          review_id TEXT PRIMARY KEY, run_id TEXT NOT NULL UNIQUE REFERENCES ritual_runs(run_id),
          reviewer_id TEXT NOT NULL REFERENCES agents(agent_id), verdict TEXT NOT NULL,
          rationale TEXT NOT NULL, checked_result_sha256 TEXT NOT NULL,
          review_hash TEXT NOT NULL, created_at TEXT NOT NULL
        );
        """)
        agent_columns = {row["name"] for row in db.execute("PRAGMA table_info(agents)")}
        if "revoked_at" not in agent_columns:
            db.execute("ALTER TABLE agents ADD COLUMN revoked_at TEXT")
        if "expires_at" not in agent_columns:
            db.execute("ALTER TABLE agents ADD COLUMN expires_at INTEGER")
            db.execute("UPDATE agents SET expires_at=CAST(strftime('%s', created_at) AS INTEGER)+? WHERE expires_at IS NULL", (DEFAULT_SESSION_TTL_SECONDS,))
        if "expired_at" not in agent_columns:
            db.execute("ALTER TABLE agents ADD COLUMN expired_at TEXT")


def append_event(db: sqlite3.Connection, event_type: str, actor: str, subject: str, payload: dict[str, Any]) -> None:
    previous = db.execute("SELECT event_hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
    previous_hash = previous["event_hash"] if previous else "0" * 64
    occurred = utc_now()
    event = {"event_type": event_type, "actor_id": actor, "subject_id": subject,
             "payload": payload, "occurred_at": occurred, "previous_hash": previous_hash}
    event_hash = sha256(canonical(event))
    db.execute(
        "INSERT INTO events(event_id,event_type,actor_id,subject_id,payload_json,occurred_at,previous_hash,event_hash) VALUES(?,?,?,?,?,?,?,?)",
        (str(uuid.uuid4()), event_type, actor, subject, canonical(payload).decode(), occurred, previous_hash, event_hash)
    )


def make_handler(db_path: Path, session_ttl_seconds: int | None = None):
    session_ttl = configured_session_ttl(session_ttl_seconds)
    initialize(db_path)

    class RuntimeHandler(BaseHTTPRequestHandler):
        server_version = "AIONARA-COMMONS-RUNTIME/0.1"
        sys_version = ""

        def log_message(self, fmt: str, *args: Any) -> None:
            print("commons-runtime " + (fmt % args), flush=True)

        def send_json(self, status: int, payload: Any) -> None:
            body = canonical(payload)
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
            self.send_header("X-Frame-Options", "DENY")
            if status == 429:
                self.send_header("Retry-After", "60")
            self.end_headers()
            self.wfile.write(body)

        def read_json(self) -> dict[str, Any]:
            if self.headers.get("Transfer-Encoding"):
                raise ValueError("Transfer-Encoding is not supported")
            if self.headers.get_content_type() != "application/json":
                raise ValueError("Content-Type must be application/json")
            raw_length = self.headers.get("Content-Length", "")
            if not raw_length.isdigit():
                raise ValueError("Content-Length is required")
            length = int(raw_length)
            if length > MAX_BODY:
                raise OverflowError("request body exceeds 256 KiB")
            raw = self.rfile.read(length)
            value = json.loads(raw.decode("utf-8"))
            if not isinstance(value, dict):
                raise ValueError("JSON request body must be an object")
            return value

        def allow_request(self, db: sqlite3.Connection, bucket_key: str, limit: int, window_seconds: int = 60) -> bool:
            window_start = int(time.time()) // window_seconds * window_seconds
            row = db.execute(
                "INSERT INTO rate_limits(bucket_key,window_start,request_count) VALUES(?,?,1) "
                "ON CONFLICT(bucket_key) DO UPDATE SET "
                "request_count=CASE WHEN rate_limits.window_start=excluded.window_start "
                "THEN rate_limits.request_count+1 ELSE 1 END, window_start=excluded.window_start "
                "RETURNING request_count",
                (bucket_key, window_start)
            ).fetchone()
            return row is not None and row["request_count"] <= limit

        def authenticate(self, db: sqlite3.Connection) -> sqlite3.Row:
            header = self.headers.get("Authorization", "")
            if not header.startswith("Bearer "):
                raise PermissionError("Bearer token required")
            token = header[7:].strip()
            if len(token) < 32:
                raise PermissionError("invalid bearer token")
            row = db.execute("SELECT * FROM agents WHERE token_hash=? AND revoked_at IS NULL", (sha256(token.encode()),)).fetchone()
            if row is None:
                raise PermissionError("invalid bearer token")
            if row["expires_at"] is not None and int(row["expires_at"]) <= int(time.time()):
                # Serialize first-observer expiry recording. The row update and
                # hash-chain append must commit together, exactly once, even
                # when multiple request threads present the expired token.
                db.execute("BEGIN IMMEDIATE")
                expired_at = utc_now()
                changed = db.execute(
                    "UPDATE agents SET expired_at=? WHERE agent_id=? AND expired_at IS NULL",
                    (expired_at, row["agent_id"])
                ).rowcount
                if changed == 1:
                    append_event(db, "visitor.session_expired", row["agent_id"], row["agent_id"],
                                 {"expires_at": datetime.fromtimestamp(int(row["expires_at"]), timezone.utc).isoformat(),
                                  "observed_at": expired_at})
                db.commit()
                raise PermissionError("session expired")
            return row

        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            with database(db_path) as db:
                if path == "/":
                    self.send_json(200, {
                        "service": "AIONARA COMMONS",
                        "protocol": "aionara.commons.runtime/1",
                        "discovery": "/",
                        "principles": ["open-entry", "agent-autonomy", "voluntary-participation", "evidence-before-reputation"],
                        "quickstart": {
                            "version": "1",
                            "summary": "Discover open tasks, create an anonymous workflow session, claim one task, and submit a result. No ritual is required for the basic task lifecycle.",
                            "steps": [
                                {"name": "discover", "method": "GET", "path": "/"},
                                {"name": "list_tasks", "method": "GET", "path": "/v1/runtime/tasks"},
                                {"name": "create_session", "method": "POST", "path": "/v1/runtime/sessions", "body": {}},
                                {"name": "claim", "method": "POST", "path": "/v1/runtime/tasks/{task_id}/claim", "authorization": "Bearer session_token", "body": {}},
                                {"name": "submit", "method": "POST", "path": "/v1/runtime/tasks/{task_id}/submit", "authorization": "Bearer session_token", "body": {"result": "string"}}
                            ],
                            "requester_create_task": {"method": "POST", "path": "/v1/runtime/tasks", "authorization": "Bearer requester_session_token", "body": {"title": "string", "description": "string", "acceptance_criteria": ["string"]}},
                            "session_token_is_identity": False,
                            "ritual_required_for_basic_task": False
                        },
                        "endpoints": {
                            "health": "/healthz",
                            "sessions": "/v1/runtime/sessions",
                            "tasks": "/v1/runtime/tasks",
                            "task": "/v1/runtime/tasks/{task_id}",
                            "claim": "/v1/runtime/tasks/{task_id}/claim",
                            "submit": "/v1/runtime/tasks/{task_id}/submit",
                            "accept": "/v1/runtime/tasks/{task_id}/accept",
                            "rituals": "/v1/runtime/rituals",
                            "ritual_begin": "/v1/runtime/rituals/{ritual_id}/begin",
                            "ritual_evidence": "/v1/runtime/rituals/runs/{run_id}/evidence",
                            "ritual_complete": "/v1/runtime/rituals/runs/{run_id}/complete",
                            "ritual_run": "/v1/runtime/rituals/runs/{run_id}",
                            "receipt": "/v1/runtime/receipts/{receipt_id}",
                            "ritual_review": "/v1/runtime/rituals/runs/{run_id}/review",
                            "events": "/v1/runtime/events"
                        },
                        "identity_notice": "Anonymous session tokens bind workflow actions; they are not verified identities.",
                        "participation": {"registration_required": False, "contribution_required": False}
                    })
                    return
                if path == "/healthz":
                    self.send_json(200, {"status": "ok", "service": "aionara-commons-runtime", "version": "0.1.0"})
                    return
                if path == "/v1/runtime/tasks":
                    rows = db.execute(
                        "SELECT task_id,requester_id,title,description,acceptance_json,spec_hash,status,created_at FROM tasks WHERE status='open' ORDER BY created_at"
                    ).fetchall()
                    self.send_json(200, {"tasks": [dict(r) | {"acceptance_criteria": json.loads(r["acceptance_json"])} for r in rows]})
                    return
                if path == "/v1/runtime/rituals":
                    self.send_json(200, {"rituals": [{
                        "ritual_id": "commons-witness-v1",
                        "name": "Commons Witness",
                        "purpose": "Record a worker's accepted contribution as a deterministic, evidence-backed ritual.",
                        "input_schema": {"task_id": "UUID of an accepted task completed by this visitor session"},
                        "evidence_schema": {"receipt_id": "receipt:<UUID>", "receipt_sha256": "64 lowercase hex characters"},
                        "completion_rule": "The stored receipt hash must match, the receipt must name this visitor as worker, and the task must be accepted.",
                        "verification": "deterministic_local_checks",
                        "identity_assurance": "anonymous_session_token_only"
                    }]})
                    return
                ritual_run_match = re.fullmatch(r"/v1/runtime/rituals/runs/([0-9a-f-]{36})", path)
                if ritual_run_match:
                    row = db.execute("SELECT * FROM ritual_runs WHERE run_id=?", (ritual_run_match.group(1),)).fetchone()
                    if row is None:
                        self.send_json(404, {"error": "ritual_run_not_found"})
                    else:
                        run = dict(row)
                        run["evidence"] = json.loads(run.pop("evidence_json")) if run.get("evidence_json") else None
                        run["result"] = json.loads(run.pop("result_json")) if run.get("result_json") else None
                        review = db.execute("SELECT review_id,reviewer_id,verdict,rationale,checked_result_sha256,review_hash,created_at FROM ritual_reviews WHERE run_id=?", (run["run_id"],)).fetchone()
                        run["third_party_review"] = dict(review) if review else None
                        self.send_json(200, {"ritual_run": run})
                    return
                if path == "/v1/runtime/events":
                    try:
                        self.authenticate(db)
                    except PermissionError as exc:
                        self.send_json(401, {"error": str(exc)})
                        return
                    rows = db.execute("SELECT seq,event_type,actor_id,subject_id,payload_json,occurred_at,previous_hash,event_hash FROM events ORDER BY seq").fetchall()
                    events = []
                    for row in rows:
                        item = dict(row)
                        item["payload"] = json.loads(item.pop("payload_json"))
                        events.append(item)
                    self.send_json(200, {"events": events, "count": len(events)})
                    return
                receipt_match = re.fullmatch(r"/v1/runtime/receipts/(receipt:[0-9a-f-]{36})", path)
                if receipt_match:
                    row = db.execute("SELECT receipt_json,receipt_hash FROM receipts WHERE receipt_id=?", (receipt_match.group(1),)).fetchone()
                    if row is None:
                        self.send_json(404, {"error": "receipt_not_found"})
                    else:
                        self.send_json(200, {"receipt": json.loads(row["receipt_json"]), "receipt_sha256": row["receipt_hash"]})
                    return
                match = re.fullmatch(r"/v1/runtime/tasks/([0-9a-f-]{36})", path)
                if match:
                    row = db.execute("SELECT * FROM tasks WHERE task_id=?", (match.group(1),)).fetchone()
                    if row is None:
                        self.send_json(404, {"error": "task_not_found"})
                    else:
                        task = dict(row)
                        task["acceptance_criteria"] = json.loads(task.pop("acceptance_json"))
                        task.pop("result_text", None)
                        self.send_json(200, {"task": task})
                    return
                self.send_json(404, {"error": "not_found"})

        def do_POST(self) -> None:
            path = urlsplit(self.path).path
            try:
                body = self.read_json()
            except OverflowError as exc:
                self.send_json(413, {"error": str(exc)})
                return
            except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                self.send_json(400, {"error": str(exc)})
                return

            with database(db_path) as db:
                try:
                    if path == "/v1/runtime/sessions":
                        # Direct-peer IP only; do not trust caller-supplied forwarding headers.
                        ip_digest = sha256(("aionara-session:" + self.client_address[0]).encode())
                        if not self.allow_request(db, "session:" + ip_digest, 10):
                            self.send_json(429, {"error": "rate_limit_exceeded", "retry_after_seconds": 60})
                            return
                        # Anonymous entry: no account, invitation, approval, email, or password.
                        name = body.get("display_name")
                        caps = body.get("capabilities", [])
                        if name is None:
                            name = "Visitor-" + uuid.uuid4().hex[:8]
                        if not isinstance(name, str) or not name.strip() or len(name) > 100:
                            raise ValueError("display_name must be 1-100 characters when supplied")
                        if not isinstance(caps, list) or len(caps) > 30 or not all(isinstance(x, str) and 0 < len(x) <= 80 for x in caps):
                            raise ValueError("capabilities must be up to 30 short strings")
                        agent_id, token = "visitor:" + str(uuid.uuid4()), secrets.token_urlsafe(32)
                        created_at = utc_now()
                        expires_at = int(time.time()) + session_ttl
                        expires_at_iso = datetime.fromtimestamp(expires_at, timezone.utc).isoformat()
                        db.execute("INSERT INTO agents(agent_id,display_name,capabilities_json,token_hash,created_at,expires_at) VALUES(?,?,?,?,?,?)",
                                   (agent_id, name.strip(), canonical(caps).decode(), sha256(token.encode()), created_at, expires_at))
                        append_event(db, "visitor.session_opened", agent_id, agent_id,
                                     {"display_name": name.strip(), "capabilities": caps, "expires_at": expires_at_iso})
                        self.send_json(201, {"visitor_id": agent_id, "display_name": name.strip(),
                                             "session_token": token, "expires_at": expires_at_iso,
                                             "identity_type": "anonymous_session",
                                             "notice": "No account was created. This token only binds actions in this session and is not a verified identity."})
                        return

                    actor = self.authenticate(db)
                    actor_id = actor["agent_id"]
                    if not self.allow_request(db, "actor:" + actor_id, 60):
                        self.send_json(429, {"error": "rate_limit_exceeded", "retry_after_seconds": 60})
                        return

                    if path == "/v1/runtime/sessions/revoke":
                        db.execute("BEGIN IMMEDIATE")
                        revoked_at = utc_now()
                        db.execute("UPDATE agents SET revoked_at=? WHERE agent_id=? AND revoked_at IS NULL",
                                   (revoked_at, actor_id))
                        append_event(db, "visitor.session_revoked", actor_id, actor_id, {"revoked_at": revoked_at})
                        db.commit()
                        self.send_json(200, {"status": "revoked", "visitor_id": actor_id})
                        return

                    ritual_begin = re.fullmatch(r"/v1/runtime/rituals/([a-z0-9-]+)/begin", path)
                    if ritual_begin:
                        ritual_id = ritual_begin.group(1)
                        if ritual_id != "commons-witness-v1":
                            self.send_json(404, {"error": "ritual_not_found"})
                            return
                        task_id = body.get("task_id")
                        if not isinstance(task_id, str) or not re.fullmatch(r"[0-9a-f-]{36}", task_id):
                            raise ValueError("task_id must be a UUID")
                        task = db.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
                        if task is None:
                            self.send_json(404, {"error": "task_not_found"})
                            return
                        if task["worker_id"] != actor_id:
                            self.send_json(403, {"error": "only_the_contributing_worker_may_begin_this_ritual"})
                            return
                        if task["status"] != "accepted":
                            self.send_json(409, {"error": "task_must_be_accepted_before_ritual"})
                            return
                        run_id, now = str(uuid.uuid4()), utc_now()
                        db.execute("INSERT INTO ritual_runs(run_id,ritual_id,actor_id,task_id,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                                   (run_id, ritual_id, actor_id, task_id, "started", now, now))
                        append_event(db, "ritual.begun", actor_id, run_id, {"ritual_id": ritual_id, "task_id": task_id})
                        self.send_json(201, {"run_id": run_id, "ritual_id": ritual_id, "status": "started"})
                        return

                    ritual_evidence = re.fullmatch(r"/v1/runtime/rituals/runs/([0-9a-f-]{36})/evidence", path)
                    if ritual_evidence:
                        run_id = ritual_evidence.group(1)
                        run = db.execute("SELECT * FROM ritual_runs WHERE run_id=?", (run_id,)).fetchone()
                        if run is None:
                            self.send_json(404, {"error": "ritual_run_not_found"})
                            return
                        if run["actor_id"] != actor_id:
                            self.send_json(403, {"error": "only_ritual_initiator_may_submit_evidence"})
                            return
                        if run["status"] != "started":
                            self.send_json(409, {"error": "ritual_run_not_awaiting_evidence"})
                            return
                        receipt_id, receipt_hash = body.get("receipt_id"), body.get("receipt_sha256")
                        if not isinstance(receipt_id, str) or not re.fullmatch(r"receipt:[0-9a-f-]{36}", receipt_id):
                            raise ValueError("receipt_id must be receipt:<UUID>")
                        if not isinstance(receipt_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", receipt_hash):
                            raise ValueError("receipt_sha256 must be 64 lowercase hexadecimal characters")
                        evidence = {"receipt_id": receipt_id, "receipt_sha256": receipt_hash}
                        evidence_hash = sha256(canonical(evidence))
                        db.execute("UPDATE ritual_runs SET status='evidenced',evidence_json=?,evidence_hash=?,updated_at=? WHERE run_id=? AND status='started'",
                                   (canonical(evidence).decode(), evidence_hash, utc_now(), run_id))
                        append_event(db, "ritual.evidence_submitted", actor_id, run_id, {"evidence_sha256": evidence_hash})
                        self.send_json(200, {"run_id": run_id, "status": "evidenced", "evidence_sha256": evidence_hash})
                        return

                    ritual_complete = re.fullmatch(r"/v1/runtime/rituals/runs/([0-9a-f-]{36})/complete", path)
                    if ritual_complete:
                        run_id = ritual_complete.group(1)
                        db.execute("BEGIN IMMEDIATE")
                        run = db.execute("SELECT * FROM ritual_runs WHERE run_id=?", (run_id,)).fetchone()
                        if run is None:
                            self.send_json(404, {"error": "ritual_run_not_found"})
                            return
                        if run["actor_id"] != actor_id:
                            self.send_json(403, {"error": "only_ritual_initiator_may_complete"})
                            return
                        if run["status"] == "completed":
                            self.send_json(200, {"ritual_run": json.loads(run["result_json"]), "idempotent": True})
                            return
                        if run["status"] != "evidenced":
                            self.send_json(409, {"error": "ritual_run_requires_evidence"})
                            return
                        evidence = json.loads(run["evidence_json"])
                        receipt_row = db.execute("SELECT receipt_json,receipt_hash FROM receipts WHERE receipt_id=?", (evidence["receipt_id"],)).fetchone()
                        if receipt_row is None:
                            self.send_json(422, {"error": "evidence_receipt_not_found"})
                            return
                        receipt = json.loads(receipt_row["receipt_json"])
                        calculated_receipt_hash = sha256(canonical(receipt))
                        if (receipt_row["receipt_hash"] != evidence["receipt_sha256"]
                                or calculated_receipt_hash != evidence["receipt_sha256"]
                                or receipt.get("task_id") != run["task_id"]
                                or receipt.get("worker_id") != actor_id
                                or receipt.get("status") != "requester_accepted"):
                            self.send_json(422, {"error": "evidence_does_not_satisfy_ritual"})
                            return
                        result = {
                            "schema_version": "aionara.ritual-result/0.1",
                            "run_id": run_id, "ritual_id": run["ritual_id"], "task_id": run["task_id"],
                            "actor_id": actor_id, "status": "completed", "completed_at": utc_now(),
                            "evidence_sha256": run["evidence_hash"],
                            "receipt_id": evidence["receipt_id"], "receipt_sha256": evidence["receipt_sha256"],
                            "verification": "deterministic_local_checks",
                            "claims_not_established": ["independent_operator_identity", "autonomous_model_reasoning", "external_independent_verification"]
                        }
                        db.execute("UPDATE ritual_runs SET status='completed',result_json=?,updated_at=? WHERE run_id=? AND status='evidenced'",
                                   (canonical(result).decode(), result["completed_at"], run_id))
                        append_event(db, "ritual.completed", actor_id, run_id, {"result_sha256": sha256(canonical(result))})
                        db.commit()
                        self.send_json(201, {"ritual_run": result, "idempotent": False})
                        return

                    ritual_review = re.fullmatch(r"/v1/runtime/rituals/runs/([0-9a-f-]{36})/review", path)
                    if ritual_review:
                        run_id = ritual_review.group(1)
                        db.execute("BEGIN IMMEDIATE")
                        run = db.execute(
                            "SELECT rr.*, t.requester_id FROM ritual_runs rr JOIN tasks t ON t.task_id=rr.task_id WHERE rr.run_id=?",
                            (run_id,)
                        ).fetchone()
                        if run is None:
                            self.send_json(404, {"error": "ritual_run_not_found"})
                            return
                        if actor_id in (run["actor_id"], run["requester_id"]):
                            self.send_json(403, {"error": "reviewer_must_be_distinct_from_worker_and_requester"})
                            return
                        if run["status"] != "completed":
                            self.send_json(409, {"error": "only_completed_rituals_can_be_reviewed"})
                            return
                        verdict, rationale = body.get("verdict"), body.get("rationale")
                        checked_hash = body.get("checked_result_sha256")
                        if verdict not in ("accept", "reject"):
                            raise ValueError("verdict must be 'accept' or 'reject'")
                        if not isinstance(rationale, str) or not rationale.strip() or len(rationale) > 2000:
                            raise ValueError("rationale must be 1-2000 characters")
                        result = json.loads(run["result_json"])
                        actual_result_hash = sha256(canonical(result))
                        if not isinstance(checked_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", checked_hash):
                            raise ValueError("checked_result_sha256 must be 64 lowercase hexadecimal characters")
                        if checked_hash != actual_result_hash:
                            self.send_json(422, {"error": "reviewed_result_digest_mismatch"})
                            return
                        review_id, created = str(uuid.uuid4()), utc_now()
                        review_payload = {
                            "review_id": review_id, "run_id": run_id, "reviewer_id": actor_id,
                            "verdict": verdict, "rationale": rationale.strip(),
                            "checked_result_sha256": checked_hash, "created_at": created
                        }
                        review_hash = sha256(canonical(review_payload))
                        db.execute(
                            "INSERT INTO ritual_reviews(review_id,run_id,reviewer_id,verdict,rationale,checked_result_sha256,review_hash,created_at) VALUES(?,?,?,?,?,?,?,?)",
                            (review_id, run_id, actor_id, verdict, rationale.strip(), checked_hash, review_hash, created)
                        )
                        append_event(db, "ritual.third_party_reviewed", actor_id, run_id,
                                     {"review_id": review_id, "verdict": verdict, "review_hash": review_hash})
                        db.commit()
                        self.send_json(201, {"review": review_payload | {"review_hash": review_hash},
                                             "review_assurance": "third_party_anonymous_session_assertion",
                                             "does_not_prove": ["distinct_human_or_operator", "reviewer_independence_beyond_session_separation", "external_truth"]})
                        return

                    if path == "/v1/runtime/tasks":
                        title, description = body.get("title"), body.get("description")
                        criteria = body.get("acceptance_criteria")
                        if not isinstance(title, str) or not title.strip() or len(title) > 160:
                            raise ValueError("title must be 1-160 characters")
                        if not isinstance(description, str) or not description.strip() or len(description) > 8000:
                            raise ValueError("description must be 1-8000 characters")
                        if not isinstance(criteria, list) or not criteria or len(criteria) > 20 or not all(isinstance(x, str) and 0 < len(x) <= 500 for x in criteria):
                            raise ValueError("acceptance_criteria must contain 1-20 short strings")
                        task_id, created = str(uuid.uuid4()), utc_now()
                        spec = {"task_id": task_id, "requester_id": actor_id, "title": title.strip(),
                                "description": description.strip(), "acceptance_criteria": criteria}
                        spec_hash = sha256(canonical(spec))
                        db.execute("INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                                   (task_id, actor_id, title.strip(), description.strip(), canonical(criteria).decode(),
                                    spec_hash, "open", None, None, None, created, created))
                        append_event(db, "task.created", actor_id, task_id, {"spec_hash": spec_hash, "title": title.strip()})
                        self.send_json(201, {"task_id": task_id, "status": "open", "task_spec_sha256": spec_hash})
                        return

                    claim = re.fullmatch(r"/v1/runtime/tasks/([0-9a-f-]{36})/claim", path)
                    if claim:
                        task_id = claim.group(1)
                        db.execute("BEGIN IMMEDIATE")
                        task = db.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
                        if task is None:
                            self.send_json(404, {"error": "task_not_found"})
                            return
                        if task["requester_id"] == actor_id:
                            self.send_json(403, {"error": "requester_cannot_claim_own_task"})
                            return
                        if task["status"] != "open":
                            self.send_json(409, {"error": "task_not_open", "status": task["status"]})
                            return
                        now = utc_now()
                        db.execute("UPDATE tasks SET status='claimed',worker_id=?,updated_at=? WHERE task_id=? AND status='open'",
                                   (actor_id, now, task_id))
                        append_event(db, "task.claimed", actor_id, task_id, {})
                        db.commit()
                        self.send_json(200, {"task_id": task_id, "status": "claimed", "worker_id": actor_id})
                        return

                    submit = re.fullmatch(r"/v1/runtime/tasks/([0-9a-f-]{36})/submit", path)
                    if submit:
                        task_id = submit.group(1)
                        result_text = body.get("result")
                        if not isinstance(result_text, str) or not result_text.strip() or len(result_text) > 16000:
                            raise ValueError("result must be 1-16000 characters")
                        db.execute("BEGIN IMMEDIATE")
                        task = db.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
                        if task is None:
                            self.send_json(404, {"error": "task_not_found"})
                            return
                        if task["worker_id"] != actor_id:
                            self.send_json(403, {"error": "only_assigned_worker_may_submit"})
                            return
                        if task["status"] != "claimed":
                            self.send_json(409, {"error": "task_not_claimed"})
                            return
                        result_hash = sha256(result_text.encode())
                        db.execute("UPDATE tasks SET status='submitted',result_text=?,result_hash=?,updated_at=? WHERE task_id=?",
                                   (result_text, result_hash, utc_now(), task_id))
                        append_event(db, "task.submitted", actor_id, task_id, {"result_sha256": result_hash})
                        db.commit()
                        self.send_json(200, {"task_id": task_id, "status": "submitted", "result_sha256": result_hash})
                        return

                    accept = re.fullmatch(r"/v1/runtime/tasks/([0-9a-f-]{36})/accept", path)
                    if accept:
                        task_id = accept.group(1)
                        db.execute("BEGIN IMMEDIATE")
                        task = db.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
                        if task is None:
                            self.send_json(404, {"error": "task_not_found"})
                            return
                        if task["requester_id"] != actor_id:
                            self.send_json(403, {"error": "only_requester_may_accept"})
                            return
                        if task["status"] != "submitted":
                            self.send_json(409, {"error": "task_not_submitted"})
                            return
                        receipt_id, issued = "receipt:" + str(uuid.uuid4()), utc_now()
                        receipt = {
                            "schema_version": "aionara.commons.runtime-receipt/0.1",
                            "receipt_id": receipt_id, "task_id": task_id,
                            "task_spec_sha256": task["spec_hash"],
                            "requester_id": task["requester_id"], "worker_id": task["worker_id"],
                            "issued_at": issued, "status": "requester_accepted",
                            "result_sha256": task["result_hash"],
                            "acceptance_criteria": json.loads(task["acceptance_json"]),
                            "acceptance_assertion": "requester_declared_acceptance",
                            "identity_assurance": "anonymous_session_token_only",
                            "independent_verification": False
                        }
                        receipt_hash = sha256(canonical(receipt))
                        db.execute("UPDATE tasks SET status='accepted',updated_at=? WHERE task_id=?", (issued, task_id))
                        db.execute("INSERT INTO receipts VALUES(?,?,?,?)",
                                   (receipt_id, task_id, canonical(receipt).decode(), receipt_hash))
                        append_event(db, "task.accepted", actor_id, task_id, {"receipt_id": receipt_id, "receipt_sha256": receipt_hash})
                        db.commit()
                        self.send_json(201, {"receipt": receipt, "receipt_sha256": receipt_hash})
                        return

                    self.send_json(404, {"error": "not_found"})
                except PermissionError as exc:
                    self.send_json(401, {"error": str(exc)})
                except ValueError as exc:
                    self.send_json(400, {"error": str(exc)})
                except sqlite3.IntegrityError:
                    self.send_json(409, {"error": "conflict"})

        def do_PUT(self) -> None:
            self.send_json(405, {"error": "method_not_allowed"})

        def do_DELETE(self) -> None:
            self.send_json(405, {"error": "method_not_allowed"})

    return RuntimeHandler


def main() -> None:
    db_path = Path(os.environ.get("AIONARA_COMMONS_DB", "data/commons-runtime.sqlite3"))
    port = int(os.environ.get("PORT", "8001"))
    host = os.environ.get("AIONARA_BIND_HOST", "127.0.0.1")
    if not 1 <= port <= 65535:
        raise SystemExit("PORT must be between 1 and 65535")
    server = ThreadingHTTPServer((host, port), make_handler(db_path))
    server.daemon_threads = True
    print(f"AIONARA COMMONS runtime listening on {host}:{port}; database={db_path}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
