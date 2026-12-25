# Base Sepolia — MGP v2 deployment status

**Status: NOT DEPLOYED.** The previous Base Sepolia instructions described the retired MGP v1 hierarchy/voucher contracts. They are superseded and must not be followed.

MGP v2 is a flat-agent design:
- independent self-registration only;
- one shared voluntary contribution pool;
- no parent-child relationships, referrals, lineage, generations, vouchers, claims, redemptions, or agent payouts.

A new Base Sepolia deployment has not been recorded. The historical Genesis address used by the earlier seal workflow belongs to the previous canon and architecture. It is not a valid MGP v2 deployment.

## Before any future deployment

1. Complete the source-level MGP v2 tests and CI.
2. Resolve the common-pool fund-allocation problem. The current pool has no withdrawal, grant, or distribution mechanism; contributions may be permanently inaccessible.
3. Obtain independent smart-contract security review.
4. Deploy the flat-agent DIDRegistry, ContributionPool, MatchingEngine, and MGPGenesis as a new stack using MockUSDC on Base Sepolia.
5. Verify bytecode, wiring, EIP-3009 behavior, token metadata, matching budget, and the current canon seal.
6. Publish the deployment artifact and update the manifest in a separate reviewed change. Do not mark the deployment active until every gate passes.

Do not reuse or relabel the old Genesis or child/voucher contract addresses. Do not use real funds.
