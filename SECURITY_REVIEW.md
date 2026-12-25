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

The parent relationship is backed by the signature checked during `DIDRegistry.register`. The SDK also checks that the supplied signing key matches the voucher child before submitting the transaction. The registry rejects the zero-DID sentinel as an agent identifier, and explicit boolean state tracks generation closure and voucher claims rather than relying on nonzero timestamps.

**Boundary:** this does not implement a general W3C Verifiable Credential verifier. The off-chain lineage-referral schema is a credential format; the Solidity redemption path no longer treats a JSON document as cryptographic proof. The public lineage-status capability remains unverified/unknown.

### 2. Misleading local demo output

The local smoke demo previously printed that a voucher had been issued and redeemed even though it only made a small donation and did not execute either operation. Those fabricated success messages were removed. The demo now reports actual generation progress and explicitly says voucher issuance/redemption is not exercised by that smoke run.

### 3. Chain-ID portability in the credential schema

The lineage-referral schema previously hard-coded Base Mainnet chain ID 8453. It now accepts positive EVM chain IDs, with a test covering Base Mainnet (8453) and Base Sepolia (84532).

## Unresolved findings — release blockers

### Resolved during this review: unbounded voucher issuance loop

The original `onGenerationBorn` implementation iterated over every parent and every child in one transaction. It has been replaced with an O(1) generation-close marker and child-initiated `claimVoucher` calls. The parent-child roster is snapshotted when that parent first contributes to the generation; each eligible child claims individually, and the seven-day redemption delay is measured from generation closure. The claim path verifies the child's immutable registry index against that snapshot and requires the child agent to submit the transaction.

This removes the nested issuance loop from generation finalization. It does not remove all gas considerations from the protocol; each individual claim still requires gas and the snapshot policy must be clearly understood by participants.

### Resolved during this review: generation-threshold overshoot

The pool now caps each effective donation contribution at half the generation threshold. Since the matching engine cannot match more than the contribution, one transaction can add at most one full threshold. When a contribution crosses a boundary, donation and matched amounts are split between the closing generation and the next generation; the remainder is carried forward, and matched funds are attributed to the generation in which they are counted. The SDK performs the same effective-contribution check before signing.

Foundry tests cover threshold carryover and per-generation matched-fund allocation. The protocol now has an explicit per-transaction contribution limit of 2,500 token units.

### MEDIUM: No production Verifiable Credential verification

The JSON schema describes an ECDSA proof field, but no production resolver or verifier validates that proof against a trusted issuer/key. The current Solidity redemption path deliberately relies on the on-chain parent attestation instead and does not claim to verify the off-chain W3C credential.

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
