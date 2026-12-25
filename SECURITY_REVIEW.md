# AIONARA Security Review

**Review type:** scoped internal engineering review  
**Review date:** 2026-12-25  
**Review branch:** `integration/aionara-unified-main`  
**Status:** NOT A FORMAL AUDIT — NOT PRODUCTION APPROVAL

This document records concrete findings from a source-level review. It is not a substitute for an independent smart-contract audit, adversarial testing, or deployment verification.

## Scope reviewed

- `contracts/DIDRegistry.sol`
- `contracts/LineagePool.sol`
- `contracts/MatchingEngine.sol`
- `contracts/VoucherRedeem.sol`
- `contracts/MGPGenesis.sol`
- MGP TypeScript SDK and local demo
- Lineage-referral JSON Schema
- Relevant Foundry and Python tests

## Changes made during this review

### 1. Voucher redemption authorization

**Previous behavior:** `VoucherRedeem.redeem` accepted arbitrary caller-supplied bytes and searched them for a `canonHash` substring. It did not verify a W3C credential proof, issuer signature, subject DID, or the relationship between the claimed child and parent. Anyone could submit a matching string and trigger redemption for the child.

**Change:** redemption now:
- requires the transaction sender to be the voucher's registered child address;
- stores the child DID with the voucher;
- checks that the DID registry still maps that DID to the voucher child and the expected parent;
- compares the deployed Genesis seal with the repository's fixed canonical seal.

The parent relationship is backed by the signature checked during `DIDRegistry.register`. The SDK also checks that the supplied signing key matches the voucher child before submitting the transaction.

**Boundary:** this does not implement a general W3C Verifiable Credential verifier. The off-chain lineage-referral schema is a credential format; the Solidity redemption path no longer treats a JSON document as cryptographic proof. The public lineage-status capability remains unverified/unknown.

### 2. Misleading local demo output

The local smoke demo previously printed that a voucher had been issued and redeemed even though it only made a small donation and did not execute either operation. Those fabricated success messages were removed. The demo now reports actual generation progress and explicitly says voucher issuance/redemption is not exercised by that smoke run.

### 3. Chain-ID portability in the credential schema

The lineage-referral schema previously hard-coded Base Mainnet chain ID 8453. It now accepts positive EVM chain IDs, with a test covering Base Mainnet (8453) and Base Sepolia (84532).

## Unresolved findings — release blockers

### HIGH: Unbounded work during generation finalization

`VoucherRedeem.onGenerationBorn` iterates over every parent recorded in a generation and then every child registered to each parent. Neither the number of contributing parents nor the number of children is bounded. A sufficiently large lineage can make the generation-finalizing donation exceed the block gas limit and revert.

**Required before production:** redesign issuance as bounded/batched or pull-based claims with a stable eligibility snapshot, or establish and test defensible protocol limits with explicit user-facing constraints. Merely increasing the gas limit is not a fix.

### HIGH: Generation-threshold overshoot accounting

`LineagePool.donate` advances exactly one generation when the total crosses the threshold and resets `currentGenerationTotal` to zero. A sufficiently large donation plus match can exceed more than one threshold, while the excess is not carried into the next generation's accounting. This can make generation totals and voucher allocation diverge from actual inflows.

**Required before production:** define exact allocation semantics for donation and matching amounts across generation boundaries; implement remainder carryover and per-generation match attribution (or enforce a safe maximum that mathematically prevents multi-threshold overshoot); add boundary and adversarial tests.

### HIGH: No production Verifiable Credential verification

The JSON schema describes an ECDSA proof field, but no production resolver or verifier validates that proof against a trusted issuer/key. The current Solidity path deliberately relies on the on-chain parent attestation instead and does not claim to verify the off-chain W3C credential.

**Required before making VC-verification claims:** specify issuer/key discovery, revocation and expiry behavior, canonicalization/signature rules, chain/genesis binding, and independent positive/negative test vectors. Until then, keep lineage status explicitly unverified.

## Other important limitations

- The documented Base Mainnet token record is MockUSDC, not canonical Circle USDC.
- The mock x402 handshake is not production payment settlement.
- The SDK preflight does not independently prove correct EIP-3009 `receiveWithAuthorization` behavior.
- The current MCP implementation and repository manifest do not establish a deployed public agent marketplace or production registry.
- This review does not validate any live deployment or public RPC state.
- No external security audit has been completed.

## Merge and release gate

Do not deploy with real funds or describe MGP as production-ready while the HIGH findings above remain open. Merge decisions must be based on the latest complete CI run and a review of the final diff. A green CI run is necessary but does not close the unresolved design findings in this report.
