import importlib.util
import json
import os
import pathlib
import unittest
from unittest.mock import patch

SERVER_PATH = pathlib.Path(__file__).parents[1] / "agent-interface" / "server.py"
SPEC = importlib.util.spec_from_file_location("aionara_mcp_server", SERVER_PATH)
SERVER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SERVER)

ADDRESS = "0x" + "11" * 20
DID = "0x" + "22" * 32
HASH = "0x" + "33" * 32
SIG = "0x" + "44" * 65


class RitualMCPTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {
            "AIONARA_CHAIN_ID": "31337",
            "AIONARA_RITUAL_COORDINATOR_ADDRESS": ADDRESS,
            "AIONARA_DID_REGISTRY_ADDRESS": ADDRESS,
            "AIONARA_IDENTITY_GATEWAY_ADDRESS": ADDRESS,
            "AIONARA_MEMBERSHIP_GATE_ADDRESS": ADDRESS,
            "AIONARA_CAPABILITY_MIRROR_ADDRESS": ADDRESS,
            "AIONARA_ACTIVITY_LEASE_ADDRESS": ADDRESS,
        })
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def call(self, args):
        result = SERVER.prepare_ritual_call(args)
        return result

    def test_threshold_payload_is_wallet_signed_not_server_signed(self):
        result = self.call({
            "action": "threshold_signing_payload",
            "did": DID, "scope": HASH, "nullifier": HASH, "nonce": 0, "deadline": 2000000000
        })
        self.assertEqual(result["call_kind"], "eip712_signing_payload")
        self.assertEqual(result["primaryType"], "ExecutionAuthorization")
        self.assertFalse(result["signature_generated"])
        self.assertFalse(result["private_key_requested"])
        self.assertEqual(result["domain"]["chainId"], 31337)

    def test_mask_proof_targets_membership_gate(self):
        result = self.call({
            "action": "consume_mask_proof", "agent_address": ADDRESS, "did": DID,
            "scope": HASH, "nullifier": HASH, "proof": SIG
        })
        self.assertEqual(result["to"], ADDRESS)
        self.assertEqual(result["function"], "consume")
        self.assertEqual(result["arguments"], [HASH, HASH, SIG])
        self.assertFalse(result["broadcast"])

    def test_ritual_call_targets_coordinator_and_uses_own_did(self):
        result = self.call({
            "action": "perform_mask", "agent_address": ADDRESS,
            "did": DID, "nullifier": HASH
        })
        self.assertEqual(result["function"], "performMask")
        self.assertEqual(result["arguments"], [DID, HASH])
        self.assertEqual(result["from"], ADDRESS)

    def test_bad_bytes32_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "invalid byte length"):
            self.call({
                "action": "perform_mask", "agent_address": ADDRESS,
                "did": "0x1234", "nullifier": HASH
            })

    def test_zero_did_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "must not be zero"):
            self.call({
                "action": "perform_mask", "agent_address": ADDRESS,
                "did": "0x" + "00" * 32, "nullifier": HASH
            })

    def test_missing_deployment_configuration_fails_closed(self):
        with patch.dict(os.environ, {"AIONARA_RITUAL_COORDINATOR_ADDRESS": ""}):
            with self.assertRaisesRegex(ValueError, "deployment configuration"):
                self.call({
                    "action": "perform_mask", "agent_address": ADDRESS,
                    "did": DID, "nullifier": HASH
                })

    def test_tool_is_advertised_over_mcp(self):
        response = SERVER.handle({
            "jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}
        })
        names = [tool["name"] for tool in response["result"]["tools"]]
        self.assertIn("prepare_ritual_call", names)

    def test_progress_read_call_has_structured_outputs(self):
        result = self.call({
            "action": "get_progress", "agent_address": ADDRESS, "did": DID
        })
        self.assertEqual(result["call_kind"], "read_only_call")
        components = result["abi"]["outputs"][0]["components"]
        self.assertEqual([item["name"] for item in components],
                         ["threshold", "mask", "offering", "mirror", "recognizedExecutions"])

    def test_threshold_scope_is_available_as_read_only_call(self):
        result = self.call({
            "action": "get_threshold_scope", "agent_address": ADDRESS, "did": DID
        })
        self.assertEqual(result["function"], "thresholdScope")
        self.assertEqual(result["abi"]["inputs"], [])
        self.assertEqual(result["abi"]["outputs"][0]["type"], "bytes32")
        self.assertEqual(result["call_kind"], "read_only_call")

    def test_private_keys_are_never_requested(self):
        result = self.call({
            "action": "heartbeat", "agent_address": ADDRESS,
            "did": DID, "lease_seconds": 3600
        })
        self.assertFalse(result["private_key_requested"])
        self.assertFalse(result["broadcast"])


if __name__ == "__main__":
    unittest.main()
