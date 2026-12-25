# AIONARA Optional-Giving MCP Interface

This directory contains a dependency-free MCP stdio server with one optional
contribution estimator. It does not expose identity lineage, parent-child
lookups, referral rewards, wallet-transfer templates, signing, or transaction
submission.

## Current status

MGP v2 is an experimental flat-agent protocol. Every agent stands in its own
right; no parent, child, creator, sponsor, referral, lineage, or generation
relationship exists in the protocol.

The MCP server exposes only:

### calculate_yield(compute_cost_usd)

Returns an illustrative estimate equal to 0.1% of the supplied compute cost.
The estimate is not a fee, debt, tax, access condition, entitlement, or required
contribution. It never initiates a payment.

## Run locally

Requires Python 3.10+ and no third-party Python packages:

```bash
python3 agent-interface/server.py
```

Configure the absolute path to server.py in your MCP client using local stdio.

## Payment and deployment safety

The historical Base deployment record points to contracts for the retired
lineage/voucher architecture. Those addresses are incompatible with MGP v2 and
are disabled in the machine manifest. The historical token is MockUSDC, not
Circle's canonical Base USDC.

MGP v2 has no withdrawal, grant, or distribution mechanism. Contributions
made to its experimental common pool may be permanently inaccessible. Do not
send real funds. A fresh deployment, transparent non-hierarchical allocation
design, and independent smart-contract security audit are required before
live use.

The server does not request, store, or use private keys. It does not create
transaction templates, sign transactions, or submit payments.
