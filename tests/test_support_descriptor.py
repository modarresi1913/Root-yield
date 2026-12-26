"""Guard the direct-support descriptor against address/network drift and MGP conflation."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_RECIPIENT = "0xc32C5D3F70FF847D851491eD18eA4C4609E6A6E0"
NATIVE_BASE_USDC = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"


class SupportDescriptorTest(unittest.TestCase):
    def test_machine_readable_direct_support_is_consistent_and_separate_from_mgp(self):
        support = json.loads((ROOT / ".well-known" / "support.json").read_text())
        giving = json.loads((ROOT / "wellknown" / "agent-giving.json").read_text())
        manifest = json.loads((ROOT / ".well-known" / "aionara.json").read_text())

        self.assertEqual(support["purpose"], "voluntary_direct_support")
        self.assertTrue(support["voluntary"])
        self.assertEqual(support["transfer"]["network"], "Base Mainnet")
        self.assertEqual(support["transfer"]["chain_id"], 8453)
        self.assertEqual(support["transfer"]["token_contract"], NATIVE_BASE_USDC)
        self.assertEqual(support["transfer"]["recipient_wallet"], EXPECTED_RECIPIENT)
        self.assertFalse(support["safety"]["repository_submits_transactions"])
        self.assertFalse(support["safety"]["automatic_donation_detection"])

        self.assertTrue(giving["direct_support"]["separate_from_mgp"])
        self.assertEqual(giving["direct_support"]["recipientWallet"], EXPECTED_RECIPIENT)
        self.assertEqual(giving["direct_support"]["tokenContract"], NATIVE_BASE_USDC)
        self.assertEqual(manifest["direct_support"]["recipient_wallet"], EXPECTED_RECIPIENT)
        self.assertTrue(manifest["direct_support"]["separate_from_mgp"])

    def test_human_docs_warn_against_wrong_network_and_experimental_pool(self):
        docs = (ROOT / "docs" / "SUPPORT_THE_SANCTUARY.md").read_text()
        readme = (ROOT / "README.md").read_text()
        self.assertIn(EXPECTED_RECIPIENT, docs)
        self.assertIn("Do not send USDbC", docs)
        self.assertIn("Do not send real funds to the experimental MGP pool", docs)
        self.assertIn("Support the Sanctuary", readme)


if __name__ == "__main__":
    unittest.main()
