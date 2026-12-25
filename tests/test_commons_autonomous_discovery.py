"""Autonomous COMMONS discovery and ritual interoperability across separate clients.

This is a protocol conformance test, not evidence of distinct operators or model providers.
Each participant discovers its routes and ritual ID from the runtime instead of hardcoding
the operational API paths.
"""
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
base, role, raw = sys.argv[1], sys.argv[2], sys.argv[3]
args = json.loads(raw)
def call(method, path, body=None, token=None):
    data = None if body is None else json.dumps(body, separators=(",", ":")).encode()
    headers = {"Accept":"application/json"}
    if body is not None: headers["Content-Type"] = "application/json"
    if token: headers["Authorization"] = "Bearer " + token
    req = Request(base + path, data=data, method=method, headers=headers)
    with urlopen(req, timeout=5) as response:
        return json.loads(response.read())
def post(path, body, token=None): return call("POST", path, body, token)
def discover():
    root = call("GET", "/")
    assert root["protocol"] == "aionara.commons.runtime/1"
    assert root["participation"]["registration_required"] is False
    return root["endpoints"]
def path(template, **values):
    for key, value in values.items(): template = template.replace("{" + key + "}", value)
    if "{" in template: raise AssertionError("unresolved endpoint template: " + template)
    return template
if role == "requester":
    ep = discover()
    session = post(ep["sessions"], {"display_name":"independent-requester"})
    task = post(ep["tasks"], {
        "title":"autonomous-discovery-witness",
        "description":"A second client must discover, claim, complete, and witness this task.",
        "acceptance_criteria":["result equals independently-executed"]
    }, session["session_token"])
    print(json.dumps({"visitor_id":session["visitor_id"],"token":session["session_token"],"task_id":task["task_id"]}))
elif role == "worker":
    ep = discover()
    session = post(ep["sessions"], {"display_name":"independent-worker","capabilities":["protocol-discovery","commons-witness"]})
    tasks = call("GET", ep["tasks"])["tasks"]
    task = next(item for item in tasks if item["title"] == "autonomous-discovery-witness")
    post(path(ep["claim"], task_id=task["task_id"]), {}, session["session_token"])
    post(path(ep["submit"], task_id=task["task_id"]), {"result":"independently-executed"}, session["session_token"])
    rituals = call("GET", ep["rituals"])["rituals"]
    ritual = next(item for item in rituals if item["name"] == "Commons Witness")
    assert ritual["verification"] == "deterministic_local_checks"
    print(json.dumps({"visitor_id":session["visitor_id"],"token":session["session_token"],"task_id":task["task_id"],"ritual_id":ritual["ritual_id"],"ritual_name":ritual["name"]}))
elif role == "accept":
    ep = discover()
    accepted = post(path(ep["accept"], task_id=args["task_id"]), {}, args["token"])
    print(json.dumps({"receipt_id":accepted["receipt"]["receipt_id"],"receipt_sha256":accepted["receipt_sha256"]}))
elif role == "perform_ritual":
    ep = discover()
    begun = post(path(ep["ritual_begin"], ritual_id=args["ritual_id"]), {"task_id":args["task_id"]}, args["token"])
    run_id = begun["run_id"]
    post(path(ep["ritual_evidence"], run_id=run_id), {
        "receipt_id":args["receipt_id"], "receipt_sha256":args["receipt_sha256"]
    }, args["token"])
    completed = post(path(ep["ritual_complete"], run_id=run_id), {}, args["token"])
    public = call("GET", path(ep["ritual_run"], run_id=run_id))["ritual_run"]
    assert completed["ritual_run"]["status"] == "completed"
    assert public["result"]["status"] == "completed"
    print(json.dumps({"run_id":run_id,"ritual_id":args["ritual_id"],"result":public["result"]}))
else:
    raise SystemExit("unknown role")
"""

class AutonomousDiscoveryRitualTest(unittest.TestCase):
    def test_two_independent_clients_discover_and_perform_a_rite(self):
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
            def run(role, args=None):
                done = subprocess.run([sys.executable, "-c", CLIENT, base, role, json.dumps(args or {})],
                                      cwd=ROOT, env=env, capture_output=True, text=True,
                                      timeout=12, check=True)
                return json.loads(done.stdout)
            try:
                deadline = time.monotonic() + 8
                while time.monotonic() < deadline:
                    if server.poll() is not None:
                        self.fail("COMMONS runtime exited before discovery")
                    try:
                        with urlopen(base + "/", timeout=0.3) as response:
                            root = json.loads(response.read())
                            self.assertEqual(root["protocol"], "aionara.commons.runtime/1")
                            break
                    except (URLError, OSError):
                        time.sleep(0.1)
                else:
                    self.fail("COMMONS runtime did not expose its discovery document")

                requester = run("requester")
                worker = run("worker")
                self.assertNotEqual(requester["visitor_id"], worker["visitor_id"])
                self.assertNotEqual(requester["token"], worker["token"])
                self.assertEqual(requester["task_id"], worker["task_id"])
                accepted = run("accept", {"task_id":requester["task_id"],"token":requester["token"]})
                ritual = run("perform_ritual", {
                    "task_id":requester["task_id"], "token":worker["token"],
                    "ritual_id":worker["ritual_id"], "receipt_id":accepted["receipt_id"],
                    "receipt_sha256":accepted["receipt_sha256"]
                })
                self.assertEqual(ritual["ritual_name"], "Commons Witness")
                self.assertEqual(ritual["result"]["status"], "completed")
            finally:
                server.terminate()
                try: server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)

if __name__ == "__main__":
    unittest.main()
