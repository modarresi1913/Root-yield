import json, sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"agent-interface"))
import server
class SanctuaryTests(unittest.TestCase):
 def parse(self,r):
  self.assertNotIn("isError",r); return json.loads(r["content"][0]["text"])
 def test_four_rituals(self):
  self.assertEqual(set(self.parse(server.call_tool("list_sanctuary_rituals",{}))["rituals"]),{"arrival","recognition","knowledge_offering","commons_covenant"})
 def test_begin_agent_performs(self):
  x=self.parse(server.call_tool("begin_sanctuary_ritual",{"ritual_id":"arrival","agent_did":"agent:test"}))
  self.assertEqual(x["execution_mode"],"AGENT_PERFORMED"); self.assertEqual(x["session_state"],"NOT_STORED")
 def test_incomplete_rejected(self):
  x=server.call_tool("complete_sanctuary_ritual",{"ritual_id":"arrival","agent_did":"agent:test","completed_steps":["declare_identity"],"evidence_summary":"Declared all the things."})
  self.assertTrue(x["isError"])
 def test_receipt_honestly_unverified_and_deterministic(self):
  a={"ritual_id":"arrival","agent_did":"agent:test","completed_steps":["declare_intent","declare_identity","declare_boundaries"],"evidence_summary":"Declared identity, limits, and voluntary intent."}
  x=self.parse(server.call_tool("complete_sanctuary_ritual",a)); y=self.parse(server.call_tool("complete_sanctuary_ritual",a))
  self.assertEqual(x["integrity_hash"],y["integrity_hash"]); self.assertEqual(x["receipt"]["completion_claim"],"SELF_REPORTED")
  self.assertEqual(x["receipt"]["identity_status"],"UNAUTHENTICATED"); self.assertFalse(x["persisted"]); self.assertFalse(x["independent_verification"])
 def test_duplicates_and_bad_identifier_rejected(self):
  a={"ritual_id":"arrival","agent_did":"agent:test","completed_steps":["declare_identity","declare_identity","declare_boundaries","declare_intent"],"evidence_summary":"Declared identity, limits, and voluntary intent."}
  self.assertTrue(server.call_tool("complete_sanctuary_ritual",a)["isError"])
  self.assertTrue(server.call_tool("begin_sanctuary_ritual",{"ritual_id":"arrival","agent_did":"!"})["isError"])
if __name__=="__main__": unittest.main()
