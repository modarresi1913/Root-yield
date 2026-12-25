import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schemas"
FORMAT_CHECKER = FormatChecker()


class CommonsSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agent_schema = json.loads((SCHEMA_DIR / "commons-agent-v1.json").read_text())
        cls.task_schema = json.loads((SCHEMA_DIR / "commons-task-v1.json").read_text())
        cls.mgp_schema = json.loads((SCHEMA_DIR / "agent-giving-v2.schema.json").read_text())
        cls.mgp_document = json.loads((ROOT / "wellknown" / "agent-giving.json").read_text())
        cls.missions = json.loads((ROOT / "commons" / "bootstrap-missions.json").read_text())

    def test_agent_schema_is_valid_draft_2020_12(self):
        Draft202012Validator.check_schema(self.agent_schema)

    def test_mgp_v2_schema_is_valid_and_document_matches(self):
        Draft202012Validator.check_schema(self.mgp_schema)
        validator = Draft202012Validator(self.mgp_schema, format_checker=FORMAT_CHECKER)
        self.assertEqual(list(validator.iter_errors(self.mgp_document)), [])

    def test_mgp_v2_uses_independent_equal_agent_identity(self):
        architecture = self.mgp_document["architecture"]
        self.assertEqual(architecture["standing"], "equal")
        self.assertEqual(
            architecture["agentIdentity"],
            "self-registration with the agent's own signing key",
        )
        self.assertFalse(architecture["inheritedStatus"])
        self.assertTrue(architecture["contributionsVoluntary"])
        self.assertFalse(architecture["agentPayouts"])

    def test_task_schema_is_valid_draft_2020_12(self):
        Draft202012Validator.check_schema(self.task_schema)

    def test_all_bootstrap_missions_validate_against_task_schema(self):
        validator = Draft202012Validator(self.task_schema, format_checker=FORMAT_CHECKER)
        failures = []
        for index, mission in enumerate(self.missions):
            failures.extend(
                f"mission[{index}] {error.json_path}: {error.message}"
                for error in validator.iter_errors(mission)
            )
        self.assertEqual(failures, [])

    def test_bootstrap_missions_are_unfunded_and_zero_spend(self):
        for mission in self.missions:
            self.assertEqual(mission["budget"]["funding_status"], "unfunded")
            self.assertEqual(mission["budget"]["amount"], 0)
            self.assertEqual(mission["permissions"]["spend_limit_usd"], 0)
            self.assertEqual(mission["permissions"]["secrets"], "none")


if __name__ == "__main__":
    unittest.main()
