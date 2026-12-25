# AIONARA Security Review

**Review type:** scoped internal engineering review  
**Review date:** 2026-12-25  
**Review branch:** `refactor/mgp-no-generations`  
**Status:** NOT A FORMAL AUDIT — NOT PRODUCTION APPROVAL

This document describes the generation-free MGP source design. It is not an independent audit and does not establish that any deployed contract uses this design.

## Accounting model

MGP uses a continuous contribution ledger. Each successful donation creates one immutable record containing the parent DID, matching amount, timestamp, and eligible-child count observed at that contribution. No generation identifiers, period closure, threshold-triggered finalization, rollover, or cross-period carryover are used.

Each child claims independently against one contribution record. The child must:
- be registered under the recorded parent DID;
- have a registry index lower than the child count snapshotted for that contribution;
- submit the claim from its own registered agent address.

The voucher amount is the configured child allocation percentage of that contribution's matching amount, divided by the snapshotted eligible-child count. A voucher becomes redeemable seven days after the contribution timestamp. A later-registered child is eligible only for later contributions, never retroactively.

## Security properties retained

- EIP-3009 authorization is consumed by the pool; donor DID must map to the supplied donor address.
- Per-parent daily donation rate limit remains enforced.
- Effective contribution cap remains 2,500 six-decimal token units per transaction.
- Matching remains constrained by the matching engine's monthly cap and finite budget.
- Each contribution has a unique monotonically increasing ID; voucher IDs bind contribution ID, parent DID, and child DID.
- Claims are one-time; redemption is child-authorized and one-time.
- Redemption rechecks the registered child address and parent relationship.
- Redemption checks the canonical Genesis seal.
- Repayment accounting remains capped by the outstanding debt.
- No administrative withdrawal or arbitrary voucher-issuance path is introduced.

## Important migration boundary

The previously documented Base Mainnet addresses are immutable deployments of the former generation-based contracts. Updating source code does not change those deployed bytecodes. They are incompatible with this contribution-ledger ABI and must be treated as legacy deployments.

**A fresh deployment of the generation-free contracts is required before the new SDK can be used against a live network.** Until new addresses, verified bytecode, token identity, and wiring are recorded, the SDK must fail closed rather than silently connect to the legacy deployment. No real-funds use is approved by this source refactor.

## Validation still required

- Run Foundry formatting, build, unit tests, fuzz tests, and invariant tests on the final branch head.
- Run TypeScript build, lint, and SDK tests.
- Add a deployment-specific integration test proving the new pool's contribution getter and voucher claim/redeem flow.
- Independently review arithmetic, rounding dust, matching budget exhaustion, reentrancy, replay behavior, and token compatibility.
- Obtain an independent smart-contract security audit before any production deployment.

## Other limitations

- The recorded Base token is MockUSDC, not canonical Circle USDC.
- The x402 demo is mock-only; the MCP transfer-template tool is not an MGP pool donation.
- No production W3C Verifiable Credential resolver or verifier is implemented.
- No independent external agent end-to-end workflow has been verified.
- A green CI run is necessary but does not replace an independent security audit.
