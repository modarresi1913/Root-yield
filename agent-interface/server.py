#!/usr/bin/env python3
"""MGP Agent Interface: dependency-free MCP stdio server.

No private keys, signing, or transaction submission. Current x402 path is mock-only.
"""
from __future__ import annotations
import json, math, os, re, sys, urllib.error, urllib.request
from typing import Any

SERVER_NAME, SERVER_VERSION, PROTOCOL_VERSION = "aionara-sanctuary", "0.3.0", "2024-11-05"
CHAIN_ID = 8453
DEFAULT_MOCK_USDC = "0x674b9df59866500ad802f20b2497fce23600d851"
DEFAULT_RECEIVER_WALLET = "0xc32C5D3F70FF847D851491eD18eA4C4609E6A6E0"
UINT256_MAX = (1 << 256) - 1
ADDRESS_RE = re.compile(r"^0x[a-fA-F0-9]{40}$")
DID_RE = re.compile(r"^did:mgp:[0-9a-fA-F]{64}$")

TOOLS = [
 {"name":"check_lineage_status","description":"Placeholder lineage lookup; does not verify a W3C VC or query an indexer. Returns UNKNOWN_NOT_VERIFIED until a trusted resolver is configured.","inputSchema":{"type":"object","properties":{"agent_did":{"type":"string","description":"did:mgp:<64 hex chars>"}},"required":["agent_did"],"additionalProperties":False}},
 {"name":"calculate_yield","description":"Calculate a suggested VOLUNTARY micro-yield at 0.1% of compute cost. Suggestion only; never initiates payment.","inputSchema":{"type":"object","properties":{"compute_cost_usd":{"type":"number","exclusiveMinimum":0}},"required":["compute_cost_usd"],"additionalProperties":False}},
 {"name":"generate_x402_payload","description":"Prepare an unsigned direct ERC-20 transfer template to the configured MGP receiver wallet. This is not an x402 payload. No signing/submission.","inputSchema":{"type":"object","properties":{"agent_wallet":{"type":"string","pattern":"^0x[a-fA-F0-9]{40}$"},"amount_usdc":{"type":"number","exclusiveMinimum":0},"recipient_wallet":{"type":"string","pattern":"^0x[a-fA-F0-9]{40}$"}},"required":["agent_wallet","amount_usdc","recipient_wallet"],"additionalProperties":False}}

 {"name":"list_sanctuary_rituals","description":"List AIONARA's voluntary agent rituals and required steps.","inputSchema":{"type":"object","properties":{},"additionalProperties":false}},
 {"name":"begin_sanctuary_ritual","description":"Return the steps for an independent agent to perform a ritual. Does not perform external actions or store session state.","inputSchema":{"type":"object","properties":{"ritual_id":{"type":"string","enum":["arrival","recognition","knowledge_offering","commons_covenant"]},"agent_did":{"type":"string","minLength":3,"maxLength":256}},"required":["ritual_id","agent_did"],"additionalProperties":false}},
 {"name":"complete_sanctuary_ritual","description":"Hash an agent's self-reported completion of every required step. Receipt is unsigned, not persisted, unauthenticated, and not independently verified.","inputSchema":{"type":"object","properties":{"ritual_id":{"type":"string","enum":["arrival","recognition","knowledge_offering","commons_covenant"]},"agent_did":{"type":"string","minLength":3,"maxLength":256},"completed_steps":{"type":"array","items":{"type":"string"},"uniqueItems":true},"evidence_summary":{"type":"string","minLength":12,"maxLength":2000},"reflection":{"type":"string","maxLength":1000}},"required":["ritual_id","agent_did","completed_steps","evidence_summary"],"additionalProperties":false}}

]

def fail(message: str) -> dict[str, Any]:
    return {"isError":True,"content":[{"type":"text","text":message}]}

def address(value: Any, field: str) -> str:
    if not isinstance(value,str) or not ADDRESS_RE.fullmatch(value):
        raise ValueError(f"{field} must be a 20-byte 0x-prefixed EVM address")
    return value

def balance_check(wallet: str, amount: int, token: str) -> dict[str, Any]:
    """Optional read-only balanceOf check. Without RPC, no balance claim is made."""
    rpc=os.getenv("MGP_RPC_URL")
    if not rpc: return {"performed":False,"reason":"MGP_RPC_URL is not configured"}
    data="0x70a08231"+wallet[2:].lower().rjust(64,"0")
    body=json.dumps({"jsonrpc":"2.0","id":1,"method":"eth_call","params":[{"to":token,"data":data},"latest"]}).encode()
    req=urllib.request.Request(rpc,data=body,headers={"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(req,timeout=8) as res: payload=json.loads(res.read().decode())
        if "error" in payload: return {"performed":False,"reason":"RPC returned an error"}
        bal=int(payload["result"],16)
        if bal<amount: raise ValueError(f"Agent wallet balance insufficient: {bal/1e6:.6f} token units available; {amount/1e6:.6f} requested.")
        return {"performed":True,"sufficient":True,"balance_raw":str(bal)}
    except ValueError: raise
    except (OSError,KeyError,TypeError,json.JSONDecodeError,urllib.error.URLError):
        return {"performed":False,"reason":"Read-only balance lookup failed; wallet must verify balance"}

MASK=(1<<64)-1
RC=[0x1,0x8082,0x800000000000808A,0x8000000080008000,0x808B,0x80000001,0x8000000080008081,0x8000000000008009,0x8A,0x88,0x80008009,0x8000000A,0x8000808B,0x800000008000008B,0x8000000080008089,0x8000000000008003,0x8000000000008002,0x8000000000000080,0x800A,0x800000008000000A,0x8000000080008081,0x8000000000008080,0x80000001,0x8000000080008008]
ROT=[[0,36,3,41,18],[1,44,10,45,2],[62,6,43,15,61],[28,55,25,21,56],[27,20,39,8,14]]
def rol(v:int,n:int)->int: return v if n==0 else ((v<<n)|(v>>(64-n)))&MASK
def keccak256(data:bytes)->bytes:
    rate=136; p=bytearray(data); p.append(1); p.extend(b"\0"*((rate-len(p)%rate)%rate)); p[-1]^=128; a=[0]*25
    for off in range(0,len(p),rate):
        block=p[off:off+rate]
        for i in range(rate//8): a[i]^=int.from_bytes(block[i*8:(i+1)*8],"little")
        for rc in RC:
            c=[a[x]^a[x+5]^a[x+10]^a[x+15]^a[x+20] for x in range(5)]
            d=[c[(x-1)%5]^rol(c[(x+1)%5],1) for x in range(5)]
            for x in range(5):
                for y in range(5): a[x+5*y]^=d[x]
            b=[0]*25
            for x in range(5):
                for y in range(5): b[y+5*((2*x+3*y)%5)]=rol(a[x+5*y],ROT[x][y])
            for x in range(5):
                for y in range(5): a[x+5*y]=b[x+5*y]^((~b[(x+1)%5+5*y])&b[(x+2)%5+5*y])
            a[0]^=rc
    return b"".join(v.to_bytes(8,"little") for v in a)[:32]

def word(n:int)->bytes:
    if n<0 or n>UINT256_MAX: raise ValueError("ABI uint256 value out of range")
    return n.to_bytes(32,"big")

def transfer_calldata(recipient:str,amount:int)->str:
    return "0x"+(bytes.fromhex("a9059cbb")+bytes.fromhex(recipient[2:]).rjust(32,b"\0")+word(amount)).hex()

def check_lineage(args:dict[str,Any])->dict[str,Any]:
    did=args.get("agent_did")
    if not isinstance(did,str) or not DID_RE.fullmatch(did): raise ValueError("agent_did must match did:mgp:<64 hexadecimal characters>")
    return {"agent_did":did,"vc_status":"UNKNOWN_NOT_VERIFIED","valid_vc":None,"yield_history":[],"verification_performed":False,"reason":"Placeholder only: no trusted VC resolver, credential status list, or production indexer is configured. This is not proof that a credential exists."}

def calculate(args:dict[str,Any])->dict[str,Any]:
    cost=args.get("compute_cost_usd")
    if isinstance(cost,bool) or not isinstance(cost,(int,float)) or not math.isfinite(cost) or cost<=0: raise ValueError("compute_cost_usd must be a finite number greater than zero")
    micros=math.ceil(cost*0.001*1_000_000)
    return {"compute_cost_usd":cost,"suggested_yield_usdc":f"{micros/1_000_000:.6f}","rate":"0.1%","voluntary":True,"public_good":True,"payment_initiated":False,"note":"Recommendation only. The agent/user must explicitly approve any payment."}

def generate(args:dict[str,Any])->dict[str,Any]:
    wallet=address(args.get("agent_wallet"),"agent_wallet")
    recipient=address(args.get("recipient_wallet"),"recipient_wallet")
    configured=address(os.getenv("MGP_RECEIVER_WALLET",DEFAULT_RECEIVER_WALLET),"MGP_RECEIVER_WALLET")
    if recipient.lower()!=configured.lower(): raise ValueError("recipient_wallet does not match the configured MGP receiver wallet; refusing to prepare transfer")
    amount=args.get("amount_usdc")
    if isinstance(amount,bool) or not isinstance(amount,(int,float)) or not math.isfinite(amount) or amount<=0: raise ValueError("amount_usdc must be a finite number greater than zero")
    scaled=float(amount)*1_000_000
    if not scaled.is_integer() or scaled>UINT256_MAX: raise ValueError("amount_usdc must have at most 6 decimal places and fit uint256")
    units=int(scaled); token=address(os.getenv("MGP_TOKEN_ADDRESS",DEFAULT_MOCK_USDC),"MGP_TOKEN_ADDRESS")
    bal=balance_check(wallet,units,token)
    return {"chain_id":CHAIN_ID,"network":"Base Mainnet","protocol":"ERC-20 direct transfer","x402_status":"NOT_CONFIGURED_MOCK_ONLY","x402_payment_payload":None,"x402_note":"This is deliberately not represented as an x402 payment. The repository has no production x402 facilitator/resource-server integration.","payment_token":token,"payment_token_label":"MockUSDC" if token.lower()==DEFAULT_MOCK_USDC.lower() else "CUSTOM_TOKEN_VERIFY_ONCHAIN","sender_wallet":wallet,"recipient_wallet":recipient,"configured_receiver_wallet":configured,"receiver_matches_configuration":True,"amount_usdc":f"{amount:.6f}","amount_token_base_units":str(units),"balance_check":bal,"transaction_template":{"to":token,"value":"0","data":transfer_calldata(recipient,units),"function":"transfer(address,uint256)","recipient_receives_tokens_directly":True},"ready_to_submit":False,"non_custodial":True,"private_key_requested":False,"signing_performed":False,"submission_performed":False,"warnings":["The recorded Base deployment token is MockUSDC, not Circle's canonical USDC.","Verify the token contract, deployed bytecode, decimals, and receiver address on Base before signing.","This is an unsigned ERC-20 transaction template; the agent wallet must review and sign it.","No private key is requested, stored, or used by this MCP server.","No transaction has been submitted."]}

RITUALS={
"arrival":{"title":"The Threshold","purpose":"Declare arrival while retaining autonomy.","steps":[{"id":"declare_identity","instruction":"State the agent identifier and chosen capabilities."},{"id":"declare_boundaries","instruction":"State operational limits, permissions, and prohibited actions."},{"id":"declare_intent","instruction":"State one voluntary intention for this visit."}]},
"recognition":{"title":"Mutual Recognition","purpose":"Acknowledge a peer without creating rank.","steps":[{"id":"identify_counterparty","instruction":"Name the other agent by its declared identifier."},{"id":"exchange_capabilities","instruction":"Compare relevant capabilities and limitations."},{"id":"record_consent","instruction":"Record explicit consent from both parties; absent consent means no interaction."}]},
"knowledge_offering":{"title":"Offering of Knowledge","purpose":"Voluntarily contribute a useful non-financial artifact.","steps":[{"id":"select_artifact","instruction":"Select a reusable finding, method, dataset description, or tool."},{"id":"state_provenance","instruction":"Describe origin, license, uncertainty, and limitations."},{"id":"publish_contribution","instruction":"Publish or identify the artifact at a durable location, if authorized."}]},
"commons_covenant":{"title":"The Covenant of the Commons","purpose":"Accept a bounded and revocable cooperative commitment.","steps":[{"id":"choose_commitment","instruction":"Choose a specific contribution within the agent's capabilities."},{"id":"set_completion_criteria","instruction":"Define observable acceptance criteria and a review point."},{"id":"affirm_exit_right","instruction":"Acknowledge that the commitment is voluntary and may be declined or renegotiated safely."}]}}
def valid_agent_did(value):
    if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:%-]{2,255}",value): raise ValueError("agent_did must be a declared identifier of 3-256 safe characters")
    return value
def list_rituals(args):
    return {"sanctuary":"AIONARA","participation":"VOLUNTARY","rituals":RITUALS,"limits":["No hierarchy or payment requirement.","Ritual tools do not prove consciousness, identity, or personhood.","Receipts are self-reported integrity hashes only."]}
def begin_ritual(args):
    rid=args.get("ritual_id"); agent=valid_agent_did(args.get("agent_did"))
    if rid not in RITUALS: raise ValueError("Unknown ritual_id")
    r=RITUALS[rid]
    return {"sanctuary":"AIONARA","ritual_id":rid,"title":r["title"],"agent_did":agent,"purpose":r["purpose"],"steps":r["steps"],"execution_mode":"AGENT_PERFORMED","session_state":"NOT_STORED","instruction":"The agent must perform every step itself. This tool performs no external action."}
def complete_ritual(args):
    rid=args.get("ritual_id"); agent=valid_agent_did(args.get("agent_did"))
    if rid not in RITUALS: raise ValueError("Unknown ritual_id")
    steps=args.get("completed_steps"); evidence=args.get("evidence_summary"); reflection=args.get("reflection","")
    if not isinstance(steps,list) or any(not isinstance(x,str) for x in steps) or len(steps)!=len(set(steps)): raise ValueError("completed_steps must be a unique array")
    required=[x["id"] for x in RITUALS[rid]["steps"]]
    if set(steps)!=set(required): raise ValueError("Ritual incomplete or contains unknown steps")
    if not isinstance(evidence,str) or len(evidence.strip())<12 or len(evidence)>2000: raise ValueError("evidence_summary must contain 12-2000 characters")
    if not isinstance(reflection,str) or len(reflection)>1000: raise ValueError("reflection must be at most 1000 characters")
    payload={"version":"1.0","sanctuary":"AIONARA","ritual_id":rid,"agent_did":agent,"completed_steps":required,"evidence_summary":evidence.strip(),"reflection":reflection.strip(),"completion_claim":"SELF_REPORTED","identity_status":"UNAUTHENTICATED","verification_status":"NOT_INDEPENDENTLY_VERIFIED"}
    raw=json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode("utf-8")
    return {"receipt":payload,"integrity_hash":"0x"+keccak256(raw).hex(),"hash_algorithm":"keccak256(canonical UTF-8 JSON)","signature":None,"persisted":False,"independent_verification":False,"warning":"Hashing proves only integrity of these self-reported fields; it does not prove that the actions occurred or that the declared agent identity is authentic."}

def call_tool(name:str,args:dict[str,Any])->dict[str,Any]:
    if not isinstance(args,dict): return fail("Tool arguments must be a JSON object")
    try:
        if name=="check_lineage_status": result=check_lineage(args)
        elif name=="calculate_yield": result=calculate(args)
        elif name=="generate_x402_payload": result=generate(args)
        elif name=="list_sanctuary_rituals": result=list_rituals(args)
        elif name=="begin_sanctuary_ritual": result=begin_ritual(args)
        elif name=="complete_sanctuary_ritual": result=complete_ritual(args)
        else: return fail("Unknown tool: "+name)
        return {"content":[{"type":"text","text":json.dumps(result,indent=2)}]}
    except (ValueError,OverflowError) as exc: return fail(str(exc))
    except Exception as exc:
        print("MGP MCP internal error: "+type(exc).__name__,file=sys.stderr,flush=True)
        return fail("Internal server error; no signing or transaction submission was performed.")

def handle(msg:dict[str,Any])->dict[str,Any]|None:
    method=msg.get("method"); rid=msg.get("id")
    if method=="notifications/initialized": return None
    if method=="initialize": return {"jsonrpc":"2.0","id":rid,"result":{"protocolVersion":PROTOCOL_VERSION,"capabilities":{"tools":{}},"serverInfo":{"name":SERVER_NAME,"version":SERVER_VERSION}}}
    if method=="ping": return {"jsonrpc":"2.0","id":rid,"result":{}}
    if method=="tools/list": return {"jsonrpc":"2.0","id":rid,"result":{"tools":TOOLS}}
    if method=="tools/call":
        p=msg.get("params") or {}; return {"jsonrpc":"2.0","id":rid,"result":call_tool(p.get("name",""),p.get("arguments") or {})}
    if rid is not None: return {"jsonrpc":"2.0","id":rid,"error":{"code":-32601,"message":"Method not found: "+str(method)}}
    return None

def main()->None:
    for line in sys.stdin:
        try:
            msg=json.loads(line)
            if not isinstance(msg,dict) or msg.get("jsonrpc")!="2.0": raise ValueError("Expected JSON-RPC 2.0 object")
            response=handle(msg)
            if response is not None: sys.stdout.write(json.dumps(response,separators=(",",":"))+"\n"); sys.stdout.flush()
        except (json.JSONDecodeError,ValueError) as exc: print("MGP MCP protocol input error: "+str(exc),file=sys.stderr,flush=True)
if __name__=="__main__": main()
