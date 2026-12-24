import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from commons.verify_receipt import canonical_json_sha256, verify


class CommonsReceiptTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.artifacts = self.root / "artifacts"
        self.artifacts.mkdir()
        (self.artifacts / "result.txt").write_text("independent test result\n", encoding="utf-8")
        self.task = {
            "schema_version": "aionara.commons.task/1.0",
            "task_id": "commons-test-task-001",
            "title": "Verify a bounded test result",
        }
        self.receipt = {
            "schema_version": "aionara.commons.receipt/1.0",
            "receipt_id": "commons-test-receipt-001",
            "task_id": self.task["task_id"],
            "task_spec_sha256": canonical_json_sha256(self.task),
            "requester_id": "requester-A",
            "worker_id": "worker-B",
            "issued_at": "2026-12-24T12:00:00Z",
            "status": "independently_verified",
            "deliverables": [{
                "path": "result.txt",
                "sha256": hashlib.sha256(b"independent test result\n").hexdigest(),
            }],
            "checks": [{"check_id": "R1", "result": "pass"}],
            "verifier_id": "verifier-C",
        }

    def tearDown(self):
        self.temp.cleanup()

    def test_valid_receipt_passes_integrity_checks(self):
        self.assertEqual(verify(self.receipt, self.task, self.artifacts), [])

    def test_task_tampering_is_detected(self):
        altered = dict(self.task, title="tampered")
        self.assertIn("task specification SHA-256 mismatch",
                      verify(self.receipt, altered, self.artifacts))

    def test_deliverable_tampering_is_detected(self):
        (self.artifacts / "result.txt").write_text("changed\n", encoding="utf-8")
        self.assertTrue(any("SHA-256 mismatch" in e
                            for e in verify(self.receipt, self.task, self.artifacts)))

    def test_empty_deliverables_are_rejected(self):
        receipt = dict(self.receipt, deliverables=[])
        self.assertIn("deliverables must contain at least one artifact",
                      verify(receipt, self.task, self.artifacts))

    def test_path_traversal_is_rejected(self):
        receipt = dict(self.receipt)
        receipt["deliverables"] = [{"path": "../outside.txt", "sha256": "0" * 64}]
        self.assertTrue(any("escapes artifacts directory" in e
                            for e in verify(receipt, self.task, self.artifacts)))

    def test_windows_path_traversal_is_rejected(self):
        receipt = dict(self.receipt)
        receipt["deliverables"] = [{"path": "..\\\\outside.txt", "sha256": "0" * 64}]
        self.assertTrue(any("safe relative path" in e
                            for e in verify(receipt, self.task, self.artifacts)))

    def test_invalid_check_result_is_rejected(self):
        receipt = dict(self.receipt, checks=[{"check_id": "R1", "result": "maybe"}])
        self.assertIn("check[0] has an unsupported result",
                      verify(receipt, self.task, self.artifacts))

    def test_worker_cannot_be_its_own_independent_verifier(self):
        receipt = dict(self.receipt, verifier_id=self.receipt["worker_id"])
        self.assertIn("independent verifier_id must differ from worker_id",
                      verify(receipt, self.task, self.artifacts))

    def test_accepted_receipt_cannot_contain_failed_checks(self):
        receipt = dict(self.receipt, checks=[{"check_id": "R1", "result": "fail"}])
        self.assertIn("accepted receipt contains a failed or unrun check",
                      verify(receipt, self.task, self.artifacts))


if __name__ == "__main__":
    unittest.main()