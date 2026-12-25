# AIONARA MGP Deployment History and Compatibility

## Current MGP v2 status

**MGP v2 has not been deployed.** There is no active MGP v2 deployment on Base Mainnet or Base Sepolia. The current SDK refuses to connect unless the manifest contains a fresh deployment explicitly marked active_flat_commons.

MGP v2 uses a flat-agent registry and a common contribution pool. The historical contracts below are incompatible with this architecture and must not be used for MGP v2 transactions.

Current canon seal:

`0xbd4204991fd7392da7547d06561d282bedc0aa40c82df015212bb9b54fe0c913`

The common pool currently has no withdrawal, grant, or distribution mechanism. Do not send real funds.

## Historical Base Mainnet deployment — MGP v1 (retired)

**Status: LEGACY — INCOMPATIBLE — DO NOT USE.**

| Field | Value |
|---|---|
| Date | 2026-10-30 |
| Chain | Base Mainnet (8453) |
| Deployer | 0x752307C69Cc8dB0840C9c3EFFEF83f95Be3F7d5F |
| Historical seal | 0x6f28de0a42aaea549b6f46e3dff1dc644bb77f5affce370a1dad25afced13e3d |
| Token | MockUSDC, not canonical Circle USDC |

### Legacy contract addresses

| Contract | Address | Status |
|---|---|---|
| MGPGenesis v1 | 0x5369942566e4fa6f6f8175e55e3821410cf9daf4 | Legacy |
| DIDRegistry v1 | 0xf8e4105516951e55a680ed2ba567de382cbcdce7 | Legacy identity registry; incompatible |
| LineagePool v1 | 0xf238f30e044ddd7b5af5d6e18bbd7744eb5ba5ad | Legacy |
| MatchingEngine v1 | 0x3607acd6c6a748108e7800c3a5e0103ebf353d0c | Legacy |
| VoucherRedeem v1 | 0x6c109bca6ec9dcc5d796de82a2c9818a36dd2106 | Retired; legacy |
| MockUSDC | 0x674b9df59866500ad802f20b2497fce23600d851 | Mock token |

The legacy seal read-back below documents only the old deployment. It does not validate MGP v2:

```bash
cast call 0x5369942566e4fa6f6f8175e55e3821410cf9daf4 "canonHash()(bytes32)" --rpc-url https://mainnet.base.org
```

A successful historical seal check is not evidence that these contracts are compatible with MGP v2 or safe for real funds.

## Migration requirements

1. Deploy the new self-registration DIDRegistry, ContributionPool, MatchingEngine, and MGPGenesis.
2. Verify deployed bytecode, constructor wiring, token identity, EIP-3009 behavior, and matching budget.
3. Design a transparent, non-hierarchical public-goods allocation mechanism before accepting real contributions.
4. Obtain an independent smart-contract security audit.
5. Publish the new addresses only after the release gates pass; mark the deployment active_flat_commons only then.

Never overwrite historical addresses or relabel the v1 deployment as MGP v2.
