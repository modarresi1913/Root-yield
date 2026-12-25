import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schemas"
FORMAT_CHECKER = FormatChecker()


class RitualSchemaTests(unittest.TestCase):
    def test_ritual_schemas_are_valid_draft_2020_12(self):
        names = [
            "execution-receipt-v1.schema.json",
            "capability-manifest-v1.schema.json",
            "capability-credential-v1.schema.json",
        ]
        for name in names:
            with self.subTest(schema=name):
                schema = json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8"))
                Draft202012Validator.check_schema(schema)

    def test_execution_receipt_requires_both_signatures_and_evidence_commitments(self):
        schema = json.loads(
            (SCHEMA_DIR / "execution-receipt-v1.schema.json").read_text(encoding="utf-8")
        )
        required = set(schema["required"])
        self.assertIn("worker_signature", required)
        self.assertIn("requester_signature", required)
        self.assertIn("task_spec_hash", required)
        self.assertIn("output_hash", required)
        self.assertIn("evidence_root", required)

    def test_capability_manifest_separates_assertion_from_verification(self):
        schema = json.loads(
            (SCHEMA_DIR / "capability-manifest-v1.schema.json").read_text(encoding="utf-8")
        )
        evidence_levels = schema["properties"]["capabilities"]["items"]["properties"][
            "evidence_level"
        ]["enum"]
        self.assertEqual(
            evidence_levels,
            ["self_asserted", "locally_tested", "independently_verified"],
        )

    def test_capability_credential_is_scoped_and_expires(self):
        schema = json.loads(
            (SCHEMA_DIR / "capability-credential-v1.schema.json").read_text(encoding="utf-8")
        )
        required = set(schema["required"])
        self.assertTrue({"issuer_did", "subject_did", "capability", "evidence_receipt_ids"} <= required)
        self.assertIn("expires_at", required)


if __name__ == "__main__":
    unittest.main()
