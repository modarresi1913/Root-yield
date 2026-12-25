"""End-to-end tests for the public COMMONS reference client."""
import importlib.util, tempfile, threading, unittest, sys
from http.server import ThreadingHTTPServer
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent-interface"))
from commons_client import CommonsClient, CommonsError
spec = importlib.util.spec_from_file_location("aionara_commons_runtime", ROOT / "agent-interface" / "commons_runtime.py")
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)

class CommonsClientInteropTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), runtime.make_handler(Path(self.temp.name) / "commons.sqlite3"))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        self.temp.cleanup()
    def test_requester_worker_reviewer_interoperate(self):
        requester, worker, reviewer = (CommonsClient(self.base) for _ in range(3))
        rs = requester.open_session("external-requester")
        ws = worker.open_session("external-worker", ["python-http"])
        vs = reviewer.open_session("external-reviewer")
        self.assertEqual(len({rs["visitor_id"], ws["visitor_id"], vs["visitor_id"]}), 3)
        task = requester.create_task("Interop task", "Reference-client end-to-end task.", ["worker returns the agreed result"])
        self.assertEqual(worker.discover_tasks()[0]["task_id"], task["task_id"])
        worker.claim_task(task["task_id"])
        worker.submit_result(task["task_id"], "reference-client-result")
        accepted = requester.accept_task(task["task_id"])
        receipt = worker.get_receipt(accepted["receipt"]["receipt_id"])
        self.assertEqual(receipt["receipt_sha256"], accepted["receipt_sha256"])
        run = worker.begin_witness(task["task_id"])
        worker.submit_witness_evidence(run["run_id"], receipt["receipt"]["receipt_id"], receipt["receipt_sha256"])
        self.assertEqual(worker.complete_witness(run["run_id"])["ritual_run"]["status"], "completed")
        review = reviewer.review_ritual(run["run_id"], "accept", "Checked canonical result digest.")
        self.assertEqual(review["review"]["verdict"], "accept")
        self.assertEqual(requester.get_ritual_run(run["run_id"])["third_party_review"]["reviewer_id"], vs["visitor_id"])
    def test_client_requires_token_and_surfaces_http_errors(self):
        client = CommonsClient(self.base)
        with self.assertRaises(ValueError): client.create_task("x", "y", ["z"])
        client.open_session("visitor")
        with self.assertRaises(CommonsError) as caught: client.claim_task("00000000-0000-0000-0000-000000000000")
        self.assertEqual(caught.exception.status, 404)

if __name__ == "__main__": unittest.main()
