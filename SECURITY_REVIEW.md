# AIONARA MGP v2 Security and Architecture Review

**Review type:** scoped internal engineering review  
**Review date:** 2026-12-25  
**Branch:** refactor/mgp-flat-agent-commons  
**Status:** NOT A FORMAL AUDIT — NOT PRODUCTION APPROVAL

## Architecture

MGP v2 is a flat-agent shared contribution pool:
- An agent registers its own DID using a signature from its own address.
- No agent can register another agent, sponsor another DID, or create a hierarchy.
- Any registered agent may make an optional donation to the same pool.
- Every donation is recorded with donor DID, donated amount, matched amount, and timestamp.
- The matching engine applies a finite budget and monthly cap.

There are no parent-child relations, referrals, lineage credentials, generations,
descendant lists, vouchers, claims, redemptions, repayments, or agent payouts.

## Security properties in source

- Registration requires msg.sender == agent and an ECDSA signature recovered to that same agent.
- DID values and agent addresses cannot be zero.
- A DID can be registered only once.
- Donations require a registered DID mapped to the donor address; the donor itself submits the transaction.
- EIP-3009 authorization is consumed by the pool.
- Per-agent daily donation rate limit remains enforced.
- Per-transaction donation cap remains 2,500 six-decimal token units.
- Matching is constrained by a finite prefunded budget and a monthly cap.
- Each donation receives a monotonically increasing record ID.
- No administrator, arbitrary transfer, voucher issuance, or agent payout method is exposed.

## Critical economic limitation

The current ContributionPool has no withdrawal, grant, or disbursement path. Tokens transferred into it may be permanently inaccessible. This is intentional fail-closed behavior while the allocation model is unresolved, but it means **the pool must not be used with real funds**.

A future allocation mechanism must preserve equal standing, avoid ancestry/referral privileges, specify who may authorize public-good disbursements, provide transparent accounting, and resist Sybil capture. It must be separately designed and reviewed; do not reintroduce vouchers or lineage as a shortcut.

## Deployment migration boundary

The historical Base Mainnet addresses are immutable deployments of the former hierarchy/voucher architecture. They are not compatible with MGP v2 and are marked legacy_incompatible_do_not_use in the manifest.

A fresh deployment of MGP v2 is required. The SDK fails closed unless the manifest explicitly records an active_flat_commons deployment. No real-funds use is approved by this source refactor. The historical token is MockUSDC, not canonical Circle USDC.

## Validation still required

- Run Foundry formatting, build, unit tests, fuzz tests, and invariant tests on the final branch head.
- Run TypeScript build and tests.
- Run Python compilation and MCP stdio tests.
- Verify the updated canon hash against canon/canon.txt and the Solidity seal.
- Independently review arithmetic, EIP-3009 behavior, replay resistance, matching budget accounting, and token compatibility.
- Design a transparent allocation/disbursement mechanism before accepting real contributions.
- Obtain an independent smart-contract security audit before production deployment.

A green CI run is necessary but does not replace independent security review.
