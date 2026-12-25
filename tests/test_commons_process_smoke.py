"""Process-isolated requester and worker smoke test using anonymous sessions."""
import json
import os
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "agent-interface" / "commons_runtime.py"

CLIENT = r"""
import json, sys
from urllib.request import Request, urlopen
base, role = sys.argv[1], sys.argv[2]
def call(method, path, body=None, token=None):
    data = None if body is None else json.dumps(body).encode()
    headers = {"Content-Type": "application/json"}
    if token: headers["Authorization"] = "Bearer " + token
    req = Request(base + path, data=data, method=method, headers=headers)
    with urlopen(req, timeout=5) as response:
        return json.loads(response.read())
if role == "requester":
    a = call("POST", "/v1/runtime/sessions", {"display_name":"process-requester"})
    task = call("POST", "/v1/runtime/tasks", {
        "title":"process-isolated-proof", "description":"Second process claims and returns this result.",
        "acceptance_criteria":["result is process-worker-complete"]
    }, a["session_token"])
    print(json.dumps({"visitor_id":a["visitor_id"],"token":a["session_token"],"task_id":task["task_id"]}))
elif role == "worker":
    a = call("POST", "/v1/runtime/sessions", {"display_name":"process-worker"})
    tasks = call("GET", "/v1/runtime/tasks")["tasks"]
    task = next(t for t in tasks if t["title"] == "process-isolated-proof")
    call("POST", f"/v1/runtime/tasks/{task['task_id']}/claim", {}, a["session_token"])
    call("POST", f"/v1/runtime/tasks/{task['task_id']}/submit", {"result":"process-worker-complete"}, a["session_token"])
    print(json.dumps({"visitor_id":a["visitor_id"],"token":a["session_token"],"task_id":task["task_id"]}))
else:
    raise SystemExit("unknown role")
"""


class ProcessIsolatedCommonsSmoke(unittest.TestCase):
    def test_public_bind_starts_without_invitation_secret(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        with TemporaryDirectory() as temp:
            env = os.environ.copy()
            env["AIONARA_BIND_HOST"] = "0.0.0.0"
            env["PORT"] = str(port)
            env["AIONARA_COMMONS_DB"] = str(Path(temp) / "commons.sqlite3")
            server = subprocess.Popen([sys.executable, str(SERVER)], cwd=ROOT, env=env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            try:
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline and server.poll() is None:
                    try:
                        with urlopen(f"http://127.0.0.1:{port}/healthz", timeout=0.3) as response:
                            self.assertEqual(response.status, 200)
                            return
                    except (URLError, OSError):
                        time.sleep(0.1)
                self.fail("public-bind runtime did not start without invitation secret")
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)

    def test_two_separate_processes_complete_open_task(self):
        with TemporaryDirectory() as temp:
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            base = f"http://127.0.0.1:{port}"
            env = os.environ.copy()
            env["PORT"] = str(port)
            env["AIONARA_COMMONS_DB"] = str(Path(temp) / "commons.sqlite3")
            env.pop("AIONARA_REGISTRATION_SECRET", None)
            server = subprocess.Popen([sys.executable, str(SERVER)], cwd=ROOT, env=env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            try:
                deadline = time.monotonic() + 8
                while time.monotonic() < deadline:
                    if server.poll() is not None:
                        self.fail("runtime exited before health check")
                    try:
                        with urlopen(base + "/healthz", timeout=0.3):
                            break
                    except (URLError, OSError):
                        time.sleep(0.1)
                else:
                    self.fail("runtime did not become healthy")
                requester = subprocess.run([sys.executable, "-c", CLIENT, base, "requester"],
                                           capture_output=True, text=True, timeout=10, check=True)
                worker = subprocess.run([sys.executable, "-c", CLIENT, base, "worker"],
                                         capture_output=True, text=True, timeout=10, check=True)
                req_data, work_data = json.loads(requester.stdout), json.loads(worker.stdout)
                self.assertNotEqual(req_data["visitor_id"], work_data["visitor_id"])
                self.assertEqual(req_data["task_id"], work_data["task_id"])
                req = Request(base + f"/v1/runtime/tasks/{req_data['task_id']}/accept",
                              data=b"{}", method="POST",
                              headers={"Content-Type":"application/json","Authorization":"Bearer "+req_data["token"]})
                with urlopen(req, timeout=5) as response:
                    accepted = json.loads(response.read())
                self.assertEqual(accepted["receipt"]["status"], "requester_accepted")
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)



    def test_three_distinct_agent_processes_complete_and_review_a_ritual(self):
        client = r"""
import hashlib, json, sys
from urllib.request import Request, urlopen
base, role, raw = sys.argv[1], sys.argv[2], sys.argv[3]
args = json.loads(raw)
def call(method, path, body=None, token=None):
    data = None if body is None else json.dumps(body).encode()
    headers = {"Content-Type": "application/json"}
    if token: headers["Authorization"] = "Bearer " + token
    req = Request(base + path, data=data, method=method, headers=headers)
    with urlopen(req, timeout=5) as response:
        return json.loads(response.read())
def post(path, body=None, token=None):
    return call("POST", path, {} if body is None else body, token)
if role == "requester_create":
    session = post("/v1/runtime/sessions", {"display_name":"process-requester"})
    task = post("/v1/runtime/tasks", {
        "title":"three-process-witness", "description":"Complete a contribution and review it from a third visitor process.",
        "acceptance_criteria":["result is process-worker-complete"]
    }, session["session_token"])
    print(json.dumps({"visitor_id":session["visitor_id"],"token":session["session_token"],"task_id":task["task_id"]}))
elif role == "worker_submit":
    session = post("/v1/runtime/sessions", {"display_name":"process-worker"})
    tasks = call("GET", "/v1/runtime/tasks")["tasks"]
    task = next(item for item in tasks if item["task_id"] == args["task_id"])
    post(f"/v1/runtime/tasks/{task['task_id']}/claim", {}, session["session_token"])
    post(f"/v1/runtime/tasks/{task['task_id']}/submit", {"result":"process-worker-complete"}, session["session_token"])
    print(json.dumps({"visitor_id":session["visitor_id"],"token":session["session_token"]}))
elif role == "requester_accept":
    accepted = post(f"/v1/runtime/tasks/{args['task_id']}/accept", {}, args["token"])
    print(json.dumps({"receipt":accepted["receipt"],"receipt_sha256":accepted["receipt_sha256"]}))
elif role == "worker_ritual":
    begun = post("/v1/runtime/rituals/commons-witness-v1/begin", {"task_id":args["task_id"]}, args["token"])
    run_id = begun["run_id"]
    post(f"/v1/runtime/rituals/runs/{run_id}/evidence", {
        "receipt_id":args["receipt_id"], "receipt_sha256":args["receipt_sha256"]
    }, args["token"])
    completed = post(f"/v1/runtime/rituals/runs/{run_id}/complete", {}, args["token"])
    print(json.dumps({"run_id":run_id,"result":completed["ritual_run"]}))
elif role == "reviewer":
    session = post("/v1/runtime/sessions", {"display_name":"process-reviewer"})
    record = call("GET", f"/v1/runtime/rituals/runs/{args['run_id']}")
    result = record["ritual_run"]["result"]
    digest = hashlib.sha256(json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
    review = post(f"/v1/runtime/rituals/runs/{args['run_id']}/review", {
        "verdict":"accept", "rationale":"Reviewed the public result and checked its exact canonical digest.",
        "checked_result_sha256":digest
    }, session["session_token"])
    print(json.dumps({"visitor_id":session["visitor_id"],"review":review["review"]}))
else:
    raise SystemExit("unknown role")
"""
        with TemporaryDirectory() as temp:
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            base = f"http://127.0.0.1:{port}"
            env = os.environ.copy()
            env["PORT"] = str(port)
            env["AIONARA_COMMONS_DB"] = str(Path(temp) / "commons.sqlite3")
            server = subprocess.Popen([sys.executable, str(SERVER)], cwd=ROOT, env=env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)

            def run_agent(role, args=None):
                completed = subprocess.run(
                    [sys.executable, "-c", client, base, role, json.dumps(args or {})],
                    cwd=ROOT, env=env, capture_output=True, text=True, timeout=12, check=True
                )
                return json.loads(completed.stdout)

            try:
                deadline = time.monotonic() + 8
                while time.monotonic() < deadline:
                    if server.poll() is not None:
                        self.fail("runtime exited before health check")
                    try:
                        with urlopen(base + "/healthz", timeout=0.3):
                            break
                    except (URLError, OSError):
                        time.sleep(0.1)
                else:
                    self.fail("runtime did not become healthy")

                requester = run_agent("requester_create")
                worker = run_agent("worker_submit", {"task_id":requester["task_id"]})
                accepted = run_agent("requester_accept", {
                    "task_id":requester["task_id"], "token":requester["token"]
                })
                ritual = run_agent("worker_ritual", {
                    "task_id":requester["task_id"], "token":worker["token"],
                    "receipt_id":accepted["receipt"]["receipt_id"],
                    "receipt_sha256":accepted["receipt_sha256"]
                })
                reviewer = run_agent("reviewer", {"run_id":ritual["run_id"]})

                visitor_ids = {requester["visitor_id"], worker["visitor_id"], reviewer["visitor_id"]}
                self.assertEqual(len(visitor_ids), 3)
                self.assertEqual(ritual["result"]["status"], "completed")
                self.assertEqual(reviewer["review"]["verdict"], "accept")
                with urlopen(base + f"/v1/runtime/rituals/runs/{ritual['run_id']}", timeout=5) as response:
                    public_record = json.loads(response.read())["ritual_run"]
                self.assertEqual(public_record["third_party_review"]["reviewer_id"], reviewer["visitor_id"])
                self.assertEqual(public_record["third_party_review"]["checked_result_sha256"],
                                 reviewer["review"]["checked_result_sha256"])
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
