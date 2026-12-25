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
import evm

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
        self.assertTrue(result["calldata"].startswith("0x"))
        self.assertEqual(result["calldata"], evm.encode_call(result["abi"], result["arguments"]))
        self.assertFalse(result["broadcast"])

    def test_ritual_call_targets_coordinator_and_uses_own_did(self):
        result = self.call({
            "action": "perform_mask", "agent_address": ADDRESS,
            "did": DID, "nullifier": HASH
        })
        self.assertEqual(result["function"], "performMask")
        self.assertEqual(result["arguments"], [DID, HASH])
        self.assertTrue(result["calldata"].startswith("0x"))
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
        self.assertIn("read_ritual_state", names)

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

    def test_ethereum_keccak_selector_matches_known_transfer_selector(self):
        abi = {"name": "transfer", "inputs": [{"type": "address"}, {"type": "uint256"}]}
        encoded = evm.encode_call(abi, [ADDRESS, 1])
        self.assertTrue(encoded.startswith("0xa9059cbb"))
        self.assertEqual(len(encoded), 2 + 8 + 64 * 2)

    def test_tuple_output_decodes_progress_struct(self):
        words = [1, 1, 0, 1, 7]
        encoded = "0x" + "".join(value.to_bytes(32, "big").hex() for value in words)
        output = {"type": "tuple", "components": [
            {"name": "threshold", "type": "bool"}, {"name": "mask", "type": "bool"},
            {"name": "offering", "type": "bool"}, {"name": "mirror", "type": "bool"},
            {"name": "recognizedExecutions", "type": "uint64"}]}
        result = evm.decode_outputs([output], encoded)
        self.assertEqual(result, {"threshold": True, "mask": True, "offering": False,
                                  "mirror": True, "recognizedExecutions": 7})

    def test_rpc_chain_mismatch_fails_before_contract_read(self):
        with patch.dict(os.environ, {"AIONARA_RPC_URL": "https://rpc.invalid"}):
            with patch.object(evm, "_rpc", return_value="0x1") as rpc:
                with self.assertRaisesRegex(RuntimeError, "chain ID mismatch"):
                    evm.read_contract_state(ADDRESS, {"name": "foo", "inputs": [], "outputs": []}, [])
                rpc.assert_called_once()

    def test_rpc_requires_deployed_bytecode(self):
        with patch.dict(os.environ, {"AIONARA_RPC_URL": "https://rpc.invalid", "AIONARA_CHAIN_ID": "31337"}):
            with patch.object(evm, "_rpc", side_effect=["0x7a69", "0x"]):
                with self.assertRaisesRegex(RuntimeError, "No contract bytecode"):
                    evm.read_contract_state(ADDRESS, {"name": "foo", "inputs": [], "outputs": []}, [])

    def test_read_ritual_state_uses_rpc_and_returns_structured_progress(self):
        state = {"threshold": True, "mask": True, "offering": False, "mirror": True,
                 "recognizedExecutions": 2}
        with patch("aionara_mcp_server.read_contract_state", return_value=state) as reader:
            result = SERVER.read_ritual_state({"action": "get_progress", "did": DID})
        self.assertEqual(result["state"], state)
        self.assertTrue(result["read_only"])
        reader.assert_called_once()


if __name__ == "__main__":
    unittest.main()
