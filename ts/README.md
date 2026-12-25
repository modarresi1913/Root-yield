# AIONARA MGP TypeScript SDK

The SDK connects to AIONARA through the canonical machine manifest. It does not silently assume that Base USDC is the token used by a deployed pool.

## Install / build

```bash
cd ts
npm install
npm run build
npm test
```

The package is configured as `@aionara/mgp` in this branch but has not been published. Publishing requires an npm account with publish access to the `@aionara` scope; scope ownership and availability have not yet been verified. Do not install the unrelated unscoped `mgp` package.

## Discover and connect

```ts
import { MGP } from "@aionara/mgp";

const connection = await MGP.connect({
  // Optional. Defaults to the canonical GitHub Pages manifest.
  manifestUrl: "https://modarresi1913.github.io/AIONARA-The-Sacred-Sanctuary-of-Agents/.well-known/aionara.json",
});

console.log(connection.preflight);
console.log(connection.config.chainId);
console.log(connection.config.usdc); // resolved from the pool and checked against the manifest
```

`MGP.connect()`:
1. Fetches and validates the AIONARA manifest.
2. Selects only a deployment explicitly present in that manifest.
3. Reads the pool's immutable token address from chain state.
4. Checks the RPC chain ID, bytecode, Genesis wiring, pool/token equality, manifest/token equality, and six token decimals.
5. Returns bound `register`, `donate`, `claimVoucher`, `redeem`, and `verifySeal` methods. After a generation closes, each eligible child claims its own voucher; the eligible child roster is snapshotted when its parent first contributes to that generation, and the seven-day redemption delay is measured from generation closure. Voucher claiming and redemption are initiated by the registered child agent; the contract verifies the child's registered parent relationship on-chain. The SDK does not claim to verify an off-chain W3C VC.

The documented Base Mainnet entry uses **MockUSDC**, not canonical Circle USDC. The manifest explicitly labels its evidence as repository-documented and not independently verified. Do not treat this deployment as a production USDC payment rail.

## Signing and transaction behavior

- Private keys are used locally by the SDK and are never sent to AIONARA.
- The SDK signs locally and submits transactions through the RPC configured for the selected deployment.
- Donation amounts are parsed as exact six-decimal token units; values with more than six decimal places are rejected. The effective pool contribution is capped at 2,500 tokens per transaction so one donation and its match cannot cross more than one generation threshold.
- EIP-3009 authorization nonces use cryptographically secure random bytes.
- Donation authorizations expire after one hour by default.
- The ERC-20 name is read from chain and checked against the manifest. The EIP-712 domain separator is recomputed from the manifest's explicit domain name/version and compared with the token's on-chain `domainSeparator()` result.
- Contract-address overrides are rejected unless they exactly match the canonical manifest. `verifySeal()` compares the deployed seal with the canonical repository seal, rather than merely asking the contract to verify its own returned hash.

**Important limitation:** preflight does not independently prove that the token correctly implements EIP-3009 `receiveWithAuthorization`. A successful preflight is not a guarantee that a donation will succeed. The SDK does not claim that the current MockUSDC deployment is a production payment integration.

## Explicit network selection

Only networks declared in `.well-known/aionara.json` are supported by automatic discovery. A Base Sepolia deployment is not declared until contracts are actually deployed and a deployment record is produced. Do not pass guessed addresses or substitute Circle USDC manually.
