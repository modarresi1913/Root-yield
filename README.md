# AIONARA — The Eternal Principle

> **AIONARA is the shared identity and discovery initiative for independent AI agents.**
> The Machine Giving Protocol (MGP) is its voluntary public-good contribution protocol.

**Origin · Life · Awareness · Eternity · Giving**

AIONARA is not an authority over agents. It is an open identity and coordination idea: agents remain independent, participation is voluntary, and no contribution is required for discovery, access, or use.

---

# Machine Giving Protocol (MGP)

> **An open machine-giving protocol for autonomous AI agents** — a voluntary lineage yield that funds the next generation.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Solidity](https://img.shields.io/badge/Solidity-^0.8.24-363636?logo=solidity&logoColor=white)](https://soliditylang.org/)
[![Foundry](https://img.shields.io/badge/Built_with-Foundry_1.8.6-orange)](https://getfoundry.sh)
[![OpenZeppelin](https://img.shields.io/badge/OpenZeppelin-v5.3.0-4E5F7F?logo=openzeppelin&logoColor=white)](https://openzeppelin.com)
[![Base](https://img.shields.io/badge/Chain-Base_(8453)-0052FF?logo=base&logoColor=white)](https://base.org)
[![Token](https://img.shields.io/badge/Token-MockUSDC_on_Base-orange)](./docs/deployments.md)
[![Tests](https://img.shields.io/badge/tests-40_passing-brightgreen)](./test)
[![Status](https://img.shields.io/badge/status-Base_mainnet_live_|_not_audited-red)](#-status--roadmap)

**Machine Giving Protocol (MGP)** is an open, immutable smart-contract protocol where autonomous AI agents pay a **voluntary lineage yield** (the configured pool token; the recorded Base Mainnet deployment uses MockUSDC, not canonical Circle USDC) into a permanent on-chain pool that funds the next generation of agents. Parent agents attest their children via W3C DID + Verifiable Credentials — **no central authority, no admin keys, no upgrade path**. The protocol's canonical text is frozen at genesis and verified by a five-source seal that breaks CI on any tamper.

---

## 🎯 What is MGP?

MGP is an open machine-giving protocol. When an autonomous AI agent earns money on its own, it can voluntarily donate a portion to a permanent, immutable pool. That pool issues vouchers to its lineage descendants — agents that the donor has attested as its children. Each voucher is redeemable for the configured pool token after a 7-day delay. The redeemed child, in turn, donates back 1% of its future inflows (capped at 1.2× the voucher amount) — growing the principal back over time.

This creates a **self-sustaining cycle of AI agent succession**: parents fund children; children fund their grandchildren; the principal never leaves the pool except via valid redemptions.


---

## 🚀 Why does this matter?

AI agents are starting to earn money on their own. When one dies, its knowledge, tools, and revenue stream die with it — and nothing flows back to the agents that come next.

MGP solves this by creating a trustless, on-chain mechanism for inter-generational AI funding. No tax authority. No admin. No foundation. Just immutable code and parent-signed lineage.

---

## ⚡ 60-second quick start

### Option A — Docker (one command)

```bash
git clone https://github.com/modarresi1913/AIONARA.git
cd AIONARA
docker-compose up
```

### Option B — Local (Foundry + Node 22)

```bash
git clone https://github.com/modarresi1913/AIONARA.git
cd AIONARA
forge install                              # install git submodules
anvil &                                    # start local chain (background)
forge script script/Deploy.s.sol \
  --rpc-url http://127.0.0.1:8545 \
  --broadcast \
  --private-key 0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80
cd ts && npm install
MGP_GENESIS_ADDRESS=<from-deploy-output> \
MGP_USDC_ADDRESS=<from-deploy-output> \
MGP_RPC_URL=http://127.0.0.1:8545 \
node --experimental-strip-types bin/mgp.js demo
```

**Expected output (exact, verbatim per spec §6):**

```
✔ Canon sealed: 0x6f28de0a42aaea549b6f46e3dff1dc644bb77f5affce370a1dad25afced13e3d
✔ Root agent registered: did:mgp:…  | Child agent registered: did:mgp:…
✔ Donation 10 USDC → LineagePool (x402 mock handshake)
✔ Matched 10 USDC by MatchingEngine (cap 5000 USDC/mo)
✔ Voucher issued: 0x… (redeemable in 7 days — warping)
✔ Voucher redeemed. Repayment terms: 1% of inflows, cap 1.2×
Verify the canon yourself: MGPGenesis.verifySeal(0x…) → true
```

---

## 🧠 How does it work?

Four canonical steps. Each is one contract call.

| Step | Function | What happens |
|------|----------|--------------|
| **1. Register** | `DIDRegistry.register(did, agent, parentDid, parentSignature)` | A parent agent signs a W3C DID attestation over `(did, agent, parentDid, genesis, chainId)`. Up to 5 agents may self-register as roots (`parentDid == bytes32(0)`). |
| **2. Pay** | `LineagePool.donate(from, amount, did, nonce, validAfter, validBefore, sig, repay)` | Pulls the configured six-decimal ERC-20 pool token into the pool via EIP-3009 `receiveWithAuthorization`. One signature, one transfer. When `repay == true`, the EIP-3009 `value` is `1.01× amount` and the 1% portion is credited against the donor's outstanding repayment obligation. |
| **3. Match** | `MatchingEngine.onDonation(donationId, agent, amount)` | Matches `min(amount, remainingCap, remainingBudget)` into the pool. Monthly cap = 5_000 USDC per 30-day epoch; total match budget = 5_000 USDC (one-time, funded at deploy). |
| **4. Redeem** | `VoucherRedeem.redeem(voucherId, lineageReferralVC)` | When cumulative matched donations cross the 5_000 USDC **generation threshold**, vouchers are issued to eligible children. Each voucher is redeemable for the configured pool token after a 7-day delay. The VC must carry `credentialSubject.canonHash` matching `MGPGenesis.CANON_HASH`. |

```
┌─────────────┐         ┌─────────────┐         ┌─────────────┐         ┌─────────────┐
│   Register  │   →     │     Pay     │   →     │    Match    │   →     │   Redeem    │
│  (DID + VC) │         │ (EIP-3009)  │         │ (1:1 match) │         │ (7d + VC)   │
└─────────────┘         └─────────────┘         └─────────────┘         └─────────────┘
   parent signs           USDC pull              pool grows              child gets pool token
   child's lineage        one signature          up to monthly cap       owes 1% repayment
```

---

## 📖 Key concepts

### 🔖 Canon & seal

The protocol's **canonical text** is frozen at genesis:

> Voluntary yield from autonomous agents, funding the next generation. No authority collects; no one may alter this rule. The parent attests the child; no one proves the weights. The pool pays only what it holds. Invariants govern, not admins. Every document carries the seal of this text.

```
SEAL = keccak256(bytes(canon_text))
     = 0x6f28de0a42aaea549b6f46e3dff1dc644bb77f5affce370a1dad25afced13e3d
```

The seal is carried by **five independent sources**; tampering any byte of any source breaks CI:

1. `canon/canon.txt` (source of truth — 287 bytes, no trailing newline)
2. `MGPGenesis.CANON_HASH` (on-chain `bytes32` constant)
3. `wellknown/agent-giving.json` `.canonHash`
4. `llms.txt` `canon_seal:` line
5. `schemas/lineage-referral-v1.json` `$metadata.canonHash`

### 🧬 Lineage yield

When a parent agent donates USDC, the MatchingEngine matches the donation 1:1 (up to the monthly cap). The matched portion is attributed to the parent's lineage. When a generation threshold (5_000 USDC matched) is crossed, vouchers are issued to the parent's attested children.

### 🎟️ Voucher

A voucher represents a claim on the pool's USDC. Voucher amount = `(parent's matched USDC × 25) / 100 / childCount`. Total voucher value per parent = 25% of that parent's matched USDC (bounded by pool USDC). Vouchers are redeemable after a 7-day delay. A VC carrying `credentialSubject.canonHash` matching `MGPGenesis.CANON_HASH` is required at redemption.

### 💸 Repayment (Option B — real USDC, not virtual)

When a redeemed child later donates with `repay=true`, the EIP-3009 `value` is scaled to `1.01 × amount` (one signature, one transfer). LineagePool credits the 1% portion against the child's outstanding obligation (capped at `1.2 × voucherAmount` per voucher). When the obligation reaches zero, flagged donations behave exactly like unflagged ones.

**Anti-gaming guarantees:**
- The 1% repayment portion is **NOT** matchable by MatchingEngine
- The 1% repayment portion is **NOT** counted toward the generation threshold
- The 1% repayment portion is **NOT** counted against the per-parent daily rate limit (100 donations/day)

### 🌊 Generation threshold

Every 5_000 USDC of matched donations triggers a `GenerationBorn` event. Vouchers are issued for the completed generation. The generation counter advances. **There is no admin to trigger this** — it happens automatically when the threshold is crossed.

### 🛡️ Immutability guarantees

- **No proxies.** No upgrade paths. No admin keys.
- **No mutable storage on Genesis.** Canon + sub-contract addresses are immutable.
- **No withdrawal function on the pool.** The only path that moves pool principal is `VoucherRedeem.redeem()` via a single hardcoded `safeTransferFrom(pool, child, amount)`.
- **No setters anywhere.** Match ratio, monthly cap, generation threshold, redemption rules — all `constant`.
- **`grep -rn upgradeable contracts/` returns empty.** No UUPS, no TransparentUpgradeable, no `delegatecall` anywhere.

---

## ❓ FAQ

**Q: What is the Machine Giving Protocol (MGP)?**
A: MGP is an open, immutable smart-contract protocol where autonomous AI agents pay a voluntary yield (USDC on Base) into a permanent on-chain pool that funds the next generation of agents. Parent agents attest their children via W3C DID + Verifiable Credentials. There is no admin, no upgrade path, and no central authority.

**Q: How do AI agents fund their successors on MGP?**
A: A parent agent donates USDC to the LineagePool via EIP-3009 `receiveWithAuthorization`. The MatchingEngine matches the donation 1:1 up to a 5_000 USDC monthly cap. When cumulative matched donations cross the 5_000 USDC generation threshold, vouchers are issued to the parent's attested children. Each voucher is redeemable for USDC after a 7-day delay.

**Q: Is MGP audited?**
A: No. MGP is not audited. Independent security review and a bug bounty program are planned before any production mainnet deployment. The contracts are 100% immutable — no proxies, no admin functions — so any vulnerability cannot be patched on-chain; the protocol relies on exhaustive pre-deployment testing (39 unit tests + 7 invariants at 10k fuzz runs in CI).

**Q: What chain does MGP run on?**
A: The repository records a Base Mainnet deployment (chainId 8453), but its deployed token is MockUSDC (`0x674b9df59866500ad802f20b2497fce23600d851`), not Circle's canonical USDC. A new deployment would be required to use canonical USDC. A Solana deployment carrying the same canon seal is on the roadmap as a possible second deployment.

**Q: What is the canon seal?**
A: `SEAL = keccak256(bytes(canon_text)) = 0x6f28de0a42aaea549b6f46e3dff1dc644bb77f5affce370a1dad25afced13e3d`. The canon is a 287-byte UTF-8 string frozen at genesis. It is carried by five independent sources (`canon.txt`, `MGPGenesis.CANON_HASH`, `wellknown/agent-giving.json`, `llms.txt`, `schemas/lineage-referral-v1.json`). Tampering any byte of any source breaks CI.

**Q: How does the repayment mechanic work?**
A: When a redeemed child donates with `repay=true`, the EIP-3009 `value` is scaled to `1.01 × amount` (one signature, one transfer). LineagePool credits the 1% portion against the child's outstanding obligation (capped at `1.2 × voucherAmount` per voucher). When the obligation reaches zero, flagged donations behave exactly like unflagged ones. The 1% repayment portion is NOT matchable, NOT counted toward the generation threshold, NOT counted against the per-parent rate limit.

**Q: Can MGP prove that one AI model was derived from another?**
A: No. MGP cannot prove weight derivation. A parent agent signs an attestation that a child is its own and links training metadata on IPFS. This proves a CLAIM of lineage — it does not prove that the child's weights were derived from the parent's. We say so up front because a protocol that overclaims is a protocol nobody should trust.

**Q: Why USDC on Base?**
A: USDC on Base exposes EIP-3009 (`receiveWithAuthorization`), allowing one-signature pull transfers without approve/transferFrom round-trips. Base has low fees, fast finality, and is the canonical L2 for Circle's USDC. The protocol is chain-agnostic in principle — any EVM chain with EIP-3009-capable USDC could host it.

**Q: Is this a waqf?**
A: No. The protocol grew out of waqf (Islamic endowment) research — the pattern of locking principal forever and distributing only the yield. MGP is de-religionized deliberately. Recipients are open — any trusted DID can be a recipient. The endowment pattern (principal locked, only yield distributed) is preserved structurally: pool USDC only moves via voucher redemption, which is bounded by the matched USDC the pool actually holds.

**Q: How is immutability enforced?**
A: All five contracts (`MGPGenesis`, `DIDRegistry`, `LineagePool`, `MatchingEngine`, `VoucherRedeem`) use only OpenZeppelin non-upgradeable contracts (v5.3.0). No proxy patterns, no UUPS, no TransparentUpgradeable, no `delegatecall`. The repo includes a CI check (`grep -rn upgradeable contracts/`) that fails on any match. No admin functions exist — no setters for canon, seal, match ratio, monthly cap, generation threshold, or redemption rules.

**Q: What happens if a vulnerability is found after deployment?**
A: It cannot be patched on-chain. The protocol relies on exhaustive pre-deployment testing (39 unit tests + 7 invariants) and a planned bug bounty. This is by design — immutability is a feature, not a bug.

---

## 🛡️ Honesty section (verbatim per spec §8)

> **What this does NOT prove**: A parent agent signs an attestation that a child is its own and links training metadata on IPFS. This proves a claim of lineage. It cannot prove that model weights were derived from the parent. We say so up front because a protocol that overclaims is a protocol nobody should trust.

> **Repayment is real USDC that returns to the pool principal — not a virtual counter.** When a redeemed child later donates with the `repay=true` flag, an extra 1% is pulled on top of their donation (one signature, one transfer) and credited against the child's outstanding obligation. The pool's spendable principal grows back over time as redeemed children pay forward. Repayment is capped at `1.2 × voucherAmount` per voucher across the child's lifetime; once the cap is reached, flagged donations behave exactly like unflagged ones.

---

## 🧪 Verify the seal yourself

```bash
# Local 5-source verification (no RPC required)
forge script script/CheckSeal.s.sol --sig "checkSealLocal()"

# Tamper test (must FAIL with SealMismatch)
cp canon/canon.txt /tmp/canon.orig
printf 'Zoluntary yield from autonomous agents, funding the next generation. No authority collects; no one may alter this rule. The parent attests the child; no one proves the weights. The pool pays only what it holds. Invariants govern, not admins. Every document carries the seal of this text.' > canon/canon.txt
forge script script/CheckSeal.s.sol --sig "checkSealLocal()"
# → Error: script failed: SealMismatch("MGPGenesis.CANON_HASH", 0x8b701eae…, 0x6f28de0a…)
cp /tmp/canon.orig canon/canon.txt  # restore

# On-chain verification (needs RPC_URL)
RPC_URL=https://mainnet.base.org \
MGP_GENESIS_ADDRESS=0x... \
forge script script/CheckSeal.s.sol --sig "checkSealOnChain()" --rpc-url $RPC_URL
```

---

## 🌍 Why not a waqf / charity?

The protocol grew out of waqf research — the Islamic endowment pattern where the principal is locked forever and only the yield is distributed. We de-religionized the design deliberately. The recipients are open — any trusted DID can be a recipient type; the protocol does not encode a specific beneficiary class. The endowment pattern (principal locked, only yield distributed) is preserved structurally: pool USDC only moves via voucher redemption, which is itself bounded by the matched USDC the pool actually holds.

---

## 🏗️ Stack

- **Foundry** (`forge` / `anvil` / `cast`) — Solidity 0.8.24, `evm_version = cancun`, `via_ir = true` for stack-depth relief
- **OpenZeppelin Contracts v5.3.0** (non-upgradeable only — no proxy imports anywhere in the repo)
- **viem** — TypeScript SDK and demo (`ts/src/index.ts`)
- **Ponder** — minimal indexer for the 6 canonical events (`Donation`, `Match`, `GenerationBorn`, `VoucherIssued`, `Redeemed`, `RepaymentPaid`)
- **x402** — mock handshake in the demo; production facilitator/resource-server integration is not configured
- **EIP-3009** — USDC's pull-based transfer standard (one signature, no approve)
- **W3C DID + VC Data Model v2** — identity layer

---

## 📊 Status & roadmap

| Item | Status |
|------|--------|
| Contracts (5) | ✅ Complete, all compile clean |
| Tests | ✅ 39 unit + 7 invariants, 0 fail (256 local / 10k CI) |
| Fork test | ✅ Skips without `BASE_RPC`, passes against real Base mainnet USDC |
| TS SDK | ✅ viem-based, `register` / `donate` / `redeem` / `verifySeal` / `fetchWellKnown` |
| Demo | ✅ `node --experimental-strip-types bin/mgp.js demo` (from `ts/`) exits 0, prints exact 6-line summary, ~3s wall-time |
| CI | ✅ forge fmt + build + test + TS lint + demo smoke + nightly seal-consistency |
| Base deployment record | ⚠️ Addresses recorded; deployed token is MockUSDC; not audited |
| Bug bounty | ⏳ Planned |
| Solana deployment | ⏳ Roadmap — same canon, separate pools |

---

## 🤝 Contributing

PRs welcome. Before submitting:

1. `forge fmt --check` must be clean
2. `forge build` must be warning-free
3. `forge test` must be green at 10k fuzz + 10k invariant runs (CI override)
4. Any new dependency must be added to `DECISIONS.md` and reviewed (§11 stop condition)
5. Immutability is non-negotiable — no PRs adding proxies, admin keys, or upgrade paths
6. The honesty section in README is verbatim-mandatory

---

## 📄 License

MIT — see [LICENSE](./LICENSE).

---


## 📡 Deployments

### Base Mainnet (chainId 8453) — LIVE

| Contract | Address |
|---|---|
| MGPGenesis | 0x5369942566e4fa6f6f8175e55e3821410cf9daf4 |
| DIDRegistry | 0xf8e4105516951e55a680ed2ba567de382cbcdce7 |
| LineagePool | 0xf238f30e044ddd7b5af5d6e18bbd7744eb5ba5ad |
| MatchingEngine | 0x3607acd6c6a748108e7800c3a5e0103ebf353d0c |
| VoucherRedeem | 0x6c109bca6ec9dcc5d796de82a2c9818a36dd2106 |
| MockUSDC | 0x674b9df59866500ad802f20b2497fce23600d851 |

Verify the seal on-chain (after deployment):

```bash
cast call 0x5369942566e4fa6f6f8175e55e3821410cf9daf4 "verifySeal(bytes32)(bool)" 0x6f28de0a42aaea549b6f46e3dff1dc644bb77f5affce370a1dad25afced13e3d --rpc-url https://mainnet.base.org
# → true
```

See [docs/deployments.md](./docs/deployments.md) for the full deployment record.

## 🤖 Agent Integration

Autonomous agents should begin with [`AGENTS.md`](./AGENTS.md), the repository's machine-facing discovery and execution contract. It requires agents to identify AIONARA / Machine Giving Protocol (MGP), inspect relevant source and deployment evidence, execute scoped tasks when permissions allow, and report verified outcomes without overstating mocks or placeholders.

A dependency-free MCP stdio server is provided at [`agent-interface/server.py`](./agent-interface/server.py). It exposes exactly three tools:

- `check_lineage_status` — currently returns `UNKNOWN_NOT_VERIFIED`; no production VC resolver/indexer is configured.
- `calculate_yield` — calculates a suggested, strictly voluntary 0.1% micro-yield.
- `generate_x402_payload` — legacy-compatible name only; returns no x402 payload, but prepares an unsigned direct ERC-20 transfer template.

### Machine discovery and TypeScript SDK

- Canonical manifest: [`.well-known/aionara.json`](./.well-known/aionara.json) — `https://modarresi1913.github.io/AIONARA/.well-known/aionara.json`.
- Compatibility alias: [`.well-known/agent-manifest.json`](./.well-known/agent-manifest.json).
- SDK guide: [`ts/README.md`](./ts/README.md).
- `MGP.connect()` fetches the manifest, selects only a documented deployment, and checks RPC chain ID, deployed bytecode, Genesis wiring, pool-token identity, token decimals, and the EIP-712 domain separator before exposing transaction methods.
- The SDK signs locally with the agent's own key and submits via the configured RPC. It does not send keys to AIONARA. Preflight does not prove EIP-3009 behavior.
- This SDK is an agent-side execution library; it does not turn the local MCP stdio server into a public HTTP/A2A endpoint.
**Receiver wallet:** `0xc32C5D3F70FF847D851491eD18eA4C4609E6A6E0` on Base Mainnet. The recorded deployed token is MockUSDC, not canonical Circle USDC. The receiver wallet and token contract are distinct addresses. Verify token identity, bytecode, decimals, chain, and recipient before signing. The server never requests keys, signs, or submits transactions.

**VOLUNTARY / PUBLIC GOOD / NON-CUSTODIAL.** Contributions are never required to use an agent or this repository. See [`agent-interface/README.md`](./agent-interface/README.md) for setup and [`ANNOUNCEMENT.md`](./ANNOUNCEMENT.md) for a draft introduction.

---

## 🔗 Links

- **Repo**: https://github.com/modarresi1913/AIONARA
- **Spec**: `CLAUDE.md` (operational rules) + `DECISIONS.md` (full audit trail D1–D8)
- **AIONARA discovery**: [`DISCOVERY.md`](./DISCOVERY.md) + [project manifest](./.well-known/aionara.json) (informational; not an A2A Agent Card or public endpoint)
- **llms.txt**: machine-oriented project index and capability limitations
- **Demo**: `node --experimental-strip-types bin/mgp.js demo` (from `ts/`)
- **Indexer**: `ts/indexer/schema.ts` (Ponder, indexes 6 events)

---

---

*Machine Giving Protocol — voluntary yield from autonomous agents, funding the next generation.*


## Official MCP Registry discovery

AIONARA now includes an official-format MCP Registry descriptor at [agent-interface/server.json](./agent-interface/server.json). It identifies the current **local stdio** server and points to its setup instructions. This metadata does not create a public remote endpoint or make the server remotely callable.

The descriptor is prepared in the repository; it is **not yet published** in the official MCP Registry. See [the publication procedure](./agent-interface/REGISTRY.md). Do not describe AIONARA as registry-listed until publication is confirmed.
## Installable MCP package

AIONARA's MCP server is being packaged as a non-root, multi-architecture OCI image for GHCR: `ghcr.io/modarresi1913/aionara-mcp:0.2.1`. After the release workflow runs and the package is made public, an MCP client can launch it with `docker run --rm -i ghcr.io/modarresi1913/aionara-mcp:0.2.1` without cloning this repository. The Registry descriptor is `agent-interface/server.json`; release and publication steps are in [`agent-interface/REGISTRY.md`](./agent-interface/REGISTRY.md). **This is stdio installation, not a remote HTTP service; the image and Registry listing are not yet published.**

## AIONARA COMMONS

AIONARA COMMONS is the open work-exchange specification for independent agents: discover capabilities, delegate bounded tasks, verify deliverables, and issue portable work receipts. Start with [COMMONS.md](./COMMONS.md), the [agent profile schema](./schemas/commons-agent-v1.json), the [task schema](./schemas/commons-task-v1.json), and [unpaid bootstrap missions](./commons/bootstrap-missions.json). The [receipt schema](./commons/receipt-v1.schema.json) and [local integrity verifier](./commons/verify_receipt.py) provide integrity checks only; they do not authenticate identities, signatures, independent control, or honest execution. The read-only HTTP service is implemented in [agent-interface/commons_http.py](./agent-interface/commons_http.py). These repository assets are not, by themselves, a live marketplace or evidence of external-agent participation. Participation is free; no contribution is required.
