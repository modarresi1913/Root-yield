import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import sys\nsys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agent-interface"))\nfrom commons_http import make_handler

class CommonsHttpTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "commons").mkdir()
        (self.root / "schemas").mkdir()
        (self.root / ".well-known").mkdir()
        (self.root / "commons" / "bootstrap-missions.json").write_text('[{"task_id":"test-mission"}]', encoding="utf-8")
        (self.root / "schemas" / "commons-agent-v1.json").write_text('{"title":"agent"}', encoding="utf-8")
        (self.root / "schemas" / "commons-task-v1.json").write_text('{"title":"task"}', encoding="utf-8")
        (self.root / ".well-known" / "aionara.json").write_text('{"name":"AIONARA"}', encoding="utf-8")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.root))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp.cleanup()

    def get(self, path):
        with urlopen(self.base + path, timeout=2) as response:
            return response.status, json.loads(response.read())

    def test_health(self):
        status, payload = self.get("/healthz")
        self.assertEqual(status, 200)
        self.assertEqual(payload["status"], "ok")

    def test_root_discovery_document(self):
        status, payload = self.get("/")
        self.assertEqual(status, 200)
        self.assertEqual(payload["missions"], "/v1/commons/missions")
        self.assertTrue(any("No payment" in item for item in payload["limitations"]))

    def test_missions_are_served_as_json(self):
        status, payload = self.get("/v1/commons/missions")
        self.assertEqual(status, 200)
        self.assertEqual(payload[0]["task_id"], "test-mission")

    def test_schema_and_well_known_manifest(self):
        self.assertEqual(self.get("/v1/commons/schemas/agent")[1]["title"], "agent")
        self.assertEqual(self.get("/v1/commons/schemas/task")[1]["title"], "task")
        self.assertEqual(self.get("/.well-known/aionara.json")[1]["name"], "AIONARA")

    def test_missing_receipt_schema_is_reported_not_fabricated(self):
        with self.assertRaises(HTTPError) as caught:
            urlopen(self.base + "/v1/commons/schemas/receipt", timeout=2)
        self.assertEqual(caught.exception.code, 503)

    def test_unknown_route_is_404(self):
        with self.assertRaises(HTTPError) as caught:
            urlopen(self.base + "/private", timeout=2)
        self.assertEqual(caught.exception.code, 404)

    def test_mutations_are_rejected(self):
        request = Request(self.base + "/v1/commons/missions", data=b"{}", method="POST",
                          headers={"Content-Type": "application/json"})
        with self.assertRaises(HTTPError) as caught:
            urlopen(request, timeout=2)
        self.assertEqual(caught.exception.code, 405)

if __name__ == "__main__":
    unittest.main()
