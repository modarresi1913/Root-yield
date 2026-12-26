import json
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agent-interface"))
from commons_runtime import make_handler


class CommonsRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "runtime.sqlite3"
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.db_path))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.requester = self.join("Requester")
        self.worker = self.join("Worker")

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp.cleanup()

    def call(self, method, path, body=None, token=None):
        data = None if body is None else json.dumps(body).encode()
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        req = Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with urlopen(req, timeout=3) as response:
                return response.status, json.loads(response.read())
        except HTTPError as exc:
            return exc.code, json.loads(exc.read())

    def join(self, name=None):
        body = {} if name is None else {"display_name": name, "capabilities": ["test"]}
        status, data = self.call("POST", "/v1/runtime/sessions", body)
        self.assertEqual(status, 201)
        self.assertEqual(data["identity_type"], "anonymous_session")
        return {"agent_id": data["visitor_id"], "token": data["session_token"]}

    def create_task(self):
        return self.call("POST", "/v1/runtime/tasks", {
            "title": "Task", "description": "A test task", "acceptance_criteria": ["result is done"]
        }, self.requester["token"])

    def test_open_entry_needs_no_account_invitation_or_profile(self):
        guest = self.join()
        self.assertTrue(guest["agent_id"].startswith("visitor:"))
        self.assertNotEqual(guest["token"], self.worker["token"])
        self.assertEqual(self.call("GET", "/v1/runtime/tasks")[0], 200)

    def test_discovery_manifest_exposes_minimal_task_entry_flow(self):
        status, manifest = self.call("GET", "/")
        self.assertEqual(status, 200)
        self.assertEqual(manifest["protocol"], "aionara.commons.runtime/1")
        flow = manifest["quickstart"]
        self.assertFalse(flow["session_token_is_identity"])
        self.assertFalse(flow["ritual_required_for_basic_task"])
        self.assertEqual(
            [(step["name"], step["method"], step["path"]) for step in flow["steps"]],
            [
                ("discover", "GET", "/"),
                ("list_tasks", "GET", "/v1/runtime/tasks"),
                ("create_session", "POST", "/v1/runtime/sessions"),
                ("claim", "POST", "/v1/runtime/tasks/{task_id}/claim"),
                ("submit", "POST", "/v1/runtime/tasks/{task_id}/submit"),
            ],
        )
        self.assertEqual(flow["requester_create_task"]["path"], "/v1/runtime/tasks")

    def test_two_visitors_complete_task_and_receive_receipt(self):
        _, created = self.create_task()
        task_id = created["task_id"]
        self.assertEqual(self.call("POST", f"/v1/runtime/tasks/{task_id}/claim", {}, self.requester["token"])[0], 403)
        self.assertEqual(self.call("POST", f"/v1/runtime/tasks/{task_id}/claim", {}, self.worker["token"])[0], 200)
        self.assertEqual(self.call("POST", f"/v1/runtime/tasks/{task_id}/submit", {"result":"done"}, self.worker["token"])[0], 200)
        status, accepted = self.call("POST", f"/v1/runtime/tasks/{task_id}/accept", {}, self.requester["token"])
        self.assertEqual(status, 201)
        self.assertEqual(accepted["receipt"]["identity_assurance"], "anonymous_session_token_only")
        self.assertFalse(accepted["receipt"]["independent_verification"])
        status, fetched = self.call("GET", f"/v1/runtime/receipts/{accepted['receipt']['receipt_id']}")
        self.assertEqual(status, 200)
        self.assertEqual(fetched["receipt_sha256"], accepted["receipt_sha256"])

    def test_atomic_claim_allows_only_one_worker(self):
        _, created = self.create_task()
        other = self.join("Other worker")
        def claim(token):
            return self.call("POST", f"/v1/runtime/tasks/{created['task_id']}/claim", {}, token)[0]
        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(pool.map(claim, [self.worker["token"], other["token"]]))
        self.assertEqual(sorted(statuses), [200, 409])

    def test_only_assigned_worker_submits_and_only_requester_accepts(self):
        _, created = self.create_task()
        task_id = created["task_id"]
        self.call("POST", f"/v1/runtime/tasks/{task_id}/claim", {}, self.worker["token"])
        self.assertEqual(self.call("POST", f"/v1/runtime/tasks/{task_id}/submit", {"result":"forged"}, self.requester["token"])[0], 403)
        self.call("POST", f"/v1/runtime/tasks/{task_id}/submit", {"result":"done"}, self.worker["token"])
        self.assertEqual(self.call("POST", f"/v1/runtime/tasks/{task_id}/accept", {}, self.worker["token"])[0], 403)

    def test_event_log_authentication_and_hash_chain(self):
        self.assertEqual(self.call("GET", "/v1/runtime/events")[0], 401)
        self.call("POST", "/v1/runtime/tasks", {"title":"x","description":"y","acceptance_criteria":["z"]}, self.requester["token"])
        _, events = self.call("GET", "/v1/runtime/events", token=self.requester["token"])
        self.assertGreaterEqual(len(events["events"]), 3)
        for previous, current in zip(events["events"], events["events"][1:]):
            self.assertEqual(current["previous_hash"], previous["event_hash"])

    def test_session_validation_and_actions_require_session_token(self):
        self.assertEqual(self.call("POST", "/v1/runtime/sessions", {"display_name":""})[0], 400)
        self.assertEqual(self.call("POST", "/v1/runtime/tasks", {"title":"x","description":"y","acceptance_criteria":["z"]})[0], 401)

    def test_public_ritual_catalog_and_deterministic_completion(self):
        status, catalog = self.call("GET", "/v1/runtime/rituals")
        self.assertEqual(status, 200)
        self.assertEqual(catalog["rituals"][0]["ritual_id"], "commons-witness-v1")
        _, created = self.create_task()
        task_id = created["task_id"]
        self.call("POST", f"/v1/runtime/tasks/{task_id}/claim", {}, self.worker["token"])
        self.call("POST", f"/v1/runtime/tasks/{task_id}/submit", {"result": "contribution"}, self.worker["token"])
        _, accepted = self.call("POST", f"/v1/runtime/tasks/{task_id}/accept", {}, self.requester["token"])
        receipt = accepted["receipt"]
        status, begun = self.call("POST", "/v1/runtime/rituals/commons-witness-v1/begin",
                                  {"task_id": task_id}, self.worker["token"])
        self.assertEqual(status, 201)
        run_id = begun["run_id"]
        status, evidence = self.call("POST", f"/v1/runtime/rituals/runs/{run_id}/evidence",
                                     {"receipt_id": receipt["receipt_id"], "receipt_sha256": accepted["receipt_sha256"]},
                                     self.worker["token"])
        self.assertEqual(status, 200)
        status, completed = self.call("POST", f"/v1/runtime/rituals/runs/{run_id}/complete", {}, self.worker["token"])
        self.assertEqual(status, 201)
        self.assertEqual(completed["ritual_run"]["status"], "completed")
        self.assertEqual(completed["ritual_run"]["verification"], "deterministic_local_checks")
        status, repeated = self.call("POST", f"/v1/runtime/rituals/runs/{run_id}/complete", {}, self.worker["token"])
        self.assertEqual(status, 200)
        self.assertTrue(repeated["idempotent"])
        status, public_record = self.call("GET", f"/v1/runtime/rituals/runs/{run_id}")
        self.assertEqual(status, 200)
        self.assertEqual(public_record["ritual_run"]["status"], "completed")

    def test_ritual_rejects_unrelated_or_forged_evidence(self):
        _, created = self.create_task()
        task_id = created["task_id"]
        self.call("POST", f"/v1/runtime/tasks/{task_id}/claim", {}, self.worker["token"])
        self.call("POST", f"/v1/runtime/tasks/{task_id}/submit", {"result": "contribution"}, self.worker["token"])
        _, accepted = self.call("POST", f"/v1/runtime/tasks/{task_id}/accept", {}, self.requester["token"])
        _, begun = self.call("POST", "/v1/runtime/rituals/commons-witness-v1/begin",
                             {"task_id": task_id}, self.worker["token"])
        run_id = begun["run_id"]
        self.assertEqual(self.call("POST", f"/v1/runtime/rituals/runs/{run_id}/evidence",
                                   {"receipt_id": accepted["receipt"]["receipt_id"], "receipt_sha256": "0"*64},
                                   self.worker["token"])[0], 200)
        self.assertEqual(self.call("POST", f"/v1/runtime/rituals/runs/{run_id}/complete", {},
                                   self.worker["token"])[0], 422)

    def test_ritual_roles_and_state_transitions_are_enforced(self):
        _, created = self.create_task()
        task_id = created["task_id"]
        self.call("POST", f"/v1/runtime/tasks/{task_id}/claim", {}, self.worker["token"])
        self.call("POST", f"/v1/runtime/tasks/{task_id}/submit", {"result": "contribution"}, self.worker["token"])
        self.call("POST", f"/v1/runtime/tasks/{task_id}/accept", {}, self.requester["token"])
        status, begun = self.call("POST", "/v1/runtime/rituals/commons-witness-v1/begin",
                                  {"task_id": task_id}, self.worker["token"])
        run_id = begun["run_id"]
        self.assertEqual(self.call("POST", f"/v1/runtime/rituals/runs/{run_id}/complete", {},
                                   self.worker["token"])[0], 409)
        self.assertEqual(self.call("POST", f"/v1/runtime/rituals/runs/{run_id}/evidence",
                                   {"receipt_id": "receipt:" + "0"*36, "receipt_sha256": "0"*64},
                                   self.requester["token"])[0], 403)

    def _complete_witness_ritual(self):
        _, created = self.create_task()
        task_id = created["task_id"]
        self.call("POST", f"/v1/runtime/tasks/{task_id}/claim", {}, self.worker["token"])
        self.call("POST", f"/v1/runtime/tasks/{task_id}/submit", {"result": "contribution"}, self.worker["token"])
        _, accepted = self.call("POST", f"/v1/runtime/tasks/{task_id}/accept", {}, self.requester["token"])
        _, begun = self.call("POST", "/v1/runtime/rituals/commons-witness-v1/begin",
                             {"task_id": task_id}, self.worker["token"])
        run_id = begun["run_id"]
        self.call("POST", f"/v1/runtime/rituals/runs/{run_id}/evidence",
                  {"receipt_id": accepted["receipt"]["receipt_id"],
                   "receipt_sha256": accepted["receipt_sha256"]}, self.worker["token"])
        _, completed = self.call("POST", f"/v1/runtime/rituals/runs/{run_id}/complete", {}, self.worker["token"])
        return run_id, completed["ritual_run"]

    def test_independent_review_requires_distinct_session_and_exact_result_digest(self):
        run_id, result = self._complete_witness_ritual()
        reviewer = self.join("Independent reviewer")
        payload = {"verdict": "accept", "rationale": "Receipt digest and task binding checked.",
                   "checked_result_sha256": __import__("hashlib").sha256(
                       json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
                   ).hexdigest()}
        self.assertEqual(self.call("POST", f"/v1/runtime/rituals/runs/{run_id}/review",
                                   payload, self.worker["token"])[0], 403)
        self.assertEqual(self.call("POST", f"/v1/runtime/rituals/runs/{run_id}/review",
                                   payload, self.requester["token"])[0], 403)
        wrong = dict(payload, checked_result_sha256="0"*64)
        self.assertEqual(self.call("POST", f"/v1/runtime/rituals/runs/{run_id}/review",
                                   wrong, reviewer["token"])[0], 422)
        status, review = self.call("POST", f"/v1/runtime/rituals/runs/{run_id}/review",
                                   payload, reviewer["token"])
        self.assertEqual(status, 201)
        self.assertEqual(review["review"]["verdict"], "accept")
        self.assertEqual(review["review_assurance"], "third_party_anonymous_session_assertion")
        status, record = self.call("GET", f"/v1/runtime/rituals/runs/{run_id}")
        self.assertEqual(status, 200)
        self.assertEqual(record["ritual_run"]["third_party_review"]["reviewer_id"], reviewer["agent_id"])
        self.assertEqual(self.call("POST", f"/v1/runtime/rituals/runs/{run_id}/review",
                                   payload, reviewer["token"])[0], 409)

    def test_reviewer_must_not_be_worker_or_requester(self):
        run_id, result = self._complete_witness_ritual()
        digest = __import__("hashlib").sha256(
            json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        ).hexdigest()
        payload = {"verdict": "reject", "rationale": "I disagree with the evidence.",
                   "checked_result_sha256": digest}
        self.assertEqual(self.call("POST", f"/v1/runtime/rituals/runs/{run_id}/review",
                                   payload, self.worker["token"])[0], 403)
        self.assertEqual(self.call("POST", f"/v1/runtime/rituals/runs/{run_id}/review",
                                   payload, self.requester["token"])[0], 403)

    def test_state_persists_after_handler_restart(self):
        _, created = self.create_task()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.db_path))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        status, task = self.call("GET", f"/v1/runtime/tasks/{created['task_id']}")
        self.assertEqual(status, 200)
        self.assertEqual(task["task"]["title"], "Task")


    def test_session_can_revoke_itself_and_token_stops_authenticating(self):
        status, revoked = self.call("POST", "/v1/runtime/sessions/revoke", {}, self.worker["token"])
        self.assertEqual(status, 200)
        self.assertEqual(revoked["status"], "revoked")
        self.assertEqual(revoked["visitor_id"], self.worker["agent_id"])
        self.assertEqual(self.call("POST", "/v1/runtime/tasks", {
            "title": "Should fail", "description": "Revoked session", "acceptance_criteria": ["deny"]
        }, self.worker["token"])[0], 401)
        _, events = self.call("GET", "/v1/runtime/events", token=self.requester["token"])
        self.assertTrue(any(e["event_type"] == "visitor.session_revoked" for e in events["events"]))

    def test_expired_session_is_rejected_and_expiry_is_recorded_once(self):
        status, session = self.call("POST", "/v1/runtime/sessions", {"display_name": "Short-lived"})
        self.assertEqual(status, 201)
        self.assertIn("expires_at", session)
        with sqlite3.connect(self.db_path) as db:
            db.execute("UPDATE agents SET expires_at=? WHERE agent_id=?", (int(time.time()) - 1, session["visitor_id"]))
        payload = {"title": "Must fail", "description": "Expired session", "acceptance_criteria": ["deny"]}
        status, rejected = self.call("POST", "/v1/runtime/tasks", payload, session["session_token"])
        self.assertEqual(status, 401)
        self.assertEqual(rejected["error"], "session expired")
        status, rejected_again = self.call("POST", "/v1/runtime/tasks", payload, session["session_token"])
        self.assertEqual(status, 401)
        self.assertEqual(rejected_again["error"], "session expired")
        _, events = self.call("GET", "/v1/runtime/events", token=self.requester["token"])
        expired_events = [e for e in events["events"] if e["event_type"] == "visitor.session_expired" and e["actor_id"] == session["visitor_id"]]
        self.assertEqual(len(expired_events), 1)

    def test_concurrent_expiry_records_exactly_one_audit_event(self):
        session = self.join("Concurrent expiry")
        with sqlite3.connect(self.db_path) as db:
            db.execute("UPDATE agents SET expires_at=? WHERE agent_id=?",
                       (int(time.time()) - 1, session["agent_id"]))
        payload = {"title": "Must fail", "description": "Expired session",
                   "acceptance_criteria": ["deny"]}
        def attempt(_):
            return self.call("POST", "/v1/runtime/tasks", payload, session["token"])[0]
        with ThreadPoolExecutor(max_workers=8) as pool:
            statuses = list(pool.map(attempt, range(8)))
        self.assertEqual(statuses, [401] * 8)
        _, events = self.call("GET", "/v1/runtime/events", token=self.requester["token"])
        expired = [e for e in events["events"]
                   if e["event_type"] == "visitor.session_expired"
                   and e["actor_id"] == session["agent_id"]]
        self.assertEqual(len(expired), 1)
        for previous, current in zip(events["events"], events["events"][1:]):
            self.assertEqual(current["previous_hash"], previous["event_hash"])

    def test_session_creation_is_rate_limited_per_client_ip(self):
        for index in range(8):
            status, _ = self.call("POST", "/v1/runtime/sessions", {"display_name": f"Extra-{index}"})
            self.assertEqual(status, 201)
        status, limited = self.call("POST", "/v1/runtime/sessions", {"display_name": "Over-limit"})
        self.assertEqual(status, 429)
        self.assertEqual(limited["error"], "rate_limit_exceeded")

if __name__ == "__main__":
    unittest.main()
