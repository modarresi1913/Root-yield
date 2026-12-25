"""Dependency-free reference client for AIONARA COMMONS."""
from __future__ import annotations
import hashlib, json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def sha256_json(value):
    return hashlib.sha256(canonical_json(value)).hexdigest()

class CommonsError(RuntimeError):
    def __init__(self, status, payload):
        self.status, self.payload = status, payload
        super().__init__(f"COMMONS HTTP {status}: {payload}")

class CommonsClient:
    """One client instance per visitor role; tokens remain local to the caller."""
    def __init__(self, base_url, token=None, timeout=10.0):
        self.base_url, self.token, self.timeout = base_url.rstrip("/"), token, timeout

    def _request(self, method, path, body=None, auth=False):
        headers, data = {"Accept": "application/json"}, None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = canonical_json(body)
        if auth:
            if not self.token: raise ValueError("this operation requires a visitor session token")
            headers["Authorization"] = "Bearer " + self.token
        req = Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            with urlopen(req, timeout=self.timeout) as response:
                raw = response.read()
                return json.loads(raw.decode("utf-8")) if raw else {}
        except HTTPError as exc:
            raw = exc.read()
            try: payload = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                payload = {"error": raw.decode("utf-8", errors="replace")}
            raise CommonsError(exc.code, payload) from exc
        except URLError as exc:
            raise ConnectionError(f"COMMONS endpoint unavailable: {exc.reason}") from exc

    def health(self): return self._request("GET", "/healthz")
    def discover_tasks(self): return self._request("GET", "/v1/runtime/tasks")["tasks"]
    def discover_rituals(self): return self._request("GET", "/v1/runtime/rituals")["rituals"]
    def open_session(self, display_name=None, capabilities=None):
        body = {}
        if display_name is not None: body["display_name"] = display_name
        if capabilities is not None: body["capabilities"] = capabilities
        result = self._request("POST", "/v1/runtime/sessions", body)
        self.token = result["session_token"]
        return result
    def create_task(self, title, description, acceptance_criteria):
        return self._request("POST", "/v1/runtime/tasks", {
            "title": title, "description": description, "acceptance_criteria": acceptance_criteria
        }, auth=True)
    def claim_task(self, task_id):
        return self._request("POST", f"/v1/runtime/tasks/{task_id}/claim", {}, auth=True)
    def submit_result(self, task_id, result):
        return self._request("POST", f"/v1/runtime/tasks/{task_id}/submit", {"result": result}, auth=True)
    def accept_task(self, task_id):
        return self._request("POST", f"/v1/runtime/tasks/{task_id}/accept", {}, auth=True)
    def get_receipt(self, receipt_id, verify=True):
        result = self._request("GET", f"/v1/runtime/receipts/{receipt_id}")
        if verify and sha256_json(result["receipt"]) != result["receipt_sha256"]:
            raise ValueError("receipt digest mismatch")
        return result
    def begin_witness(self, task_id):
        return self._request("POST", "/v1/runtime/rituals/commons-witness-v1/begin",
                             {"task_id": task_id}, auth=True)
    def submit_witness_evidence(self, run_id, receipt_id, receipt_sha256):
        return self._request("POST", f"/v1/runtime/rituals/runs/{run_id}/evidence",
                             {"receipt_id": receipt_id, "receipt_sha256": receipt_sha256}, auth=True)
    def complete_witness(self, run_id):
        return self._request("POST", f"/v1/runtime/rituals/runs/{run_id}/complete", {}, auth=True)
    def get_ritual_run(self, run_id):
        return self._request("GET", f"/v1/runtime/rituals/runs/{run_id}")["ritual_run"]
    def review_ritual(self, run_id, verdict, rationale):
        result = self.get_ritual_run(run_id).get("result")
        if not isinstance(result, dict): raise ValueError("ritual has no completed public result")
        return self._request("POST", f"/v1/runtime/rituals/runs/{run_id}/review", {
            "verdict": verdict, "rationale": rationale, "checked_result_sha256": sha256_json(result)
        }, auth=True)
