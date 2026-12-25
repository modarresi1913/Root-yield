# Base Sepolia deployment procedure

**Status: NOT DEPLOYED.** This document prepares a controlled testnet deployment; it is not evidence that contracts exist on Base Sepolia.

## Preconditions

1. Use a fresh, disposable deployer wallet created specifically for Base Sepolia. Do not reuse the wallet holding mainnet assets.
2. Fund it with Base Sepolia test ETH from a trusted faucet.
3. Keep the private key only in your local shell or a local secret manager. Never paste it into ChatGPT, an issue, a pull request, a repository file, or a CI log.
4. Use the repository's `MockUSDC` deployment path. Do not set `USDC_ADDRESS` to Circle mainnet USDC or any guessed token address.

## Deploy

From the repository root, with Foundry installed:

```bash
export PRIVATE_KEY=0x<YOUR_DISPOSABLE_BASE_SEPOLIA_PRIVATE_KEY>
forge script script/Deploy.s.sol \
  --rpc-url https://sepolia.base.org \
  --broadcast \
  --private-key "$PRIVATE_KEY"
unset PRIVATE_KEY
```

The script deploys MockUSDC, funds the MatchingEngine with the configured initial match budget, then deploys DIDRegistry, VoucherRedeem, MatchingEngine, LineagePool, and MGPGenesis. It writes a chain-specific local artifact to:

```text
deployments/84532.json
```

The chain-specific output prevents a testnet run from overwriting the legacy `deployed-addresses.json` mainnet record. The generated artifact contains the chain ID, network label, deployer, contract addresses, and token address.

## Verify before publishing

Do not copy the addresses into `.well-known/aionara.json` merely because the script completed. First:

1. Confirm the RPC reports chain ID `84532`.
2. Open each address in the Base Sepolia block explorer and confirm deployed bytecode.
3. Read Genesis getters and confirm they match the artifact.
4. Read `LineagePool.usdc()` and confirm it equals the deployed MockUSDC address.
5. Read token `name()`, `symbol()`, `decimals()`, and `domainSeparator()`; compare the latter with the expected EIP-712 domain (`FiatToken`, version `2`, chain ID `84532`, verifying contract = token).
6. Verify the MGP canon seal against the deployed Genesis contract.
7. Run the SDK preflight against chain ID `84532` using a local RPC URL and the generated addresses.

Only after those checks pass should a separate PR add the Base Sepolia deployment to the canonical manifest and update the schema/tests. Keep the deployment labeled as testnet and MockUSDC. Never replace the Base Mainnet entry.

## What this procedure does not do

- It does not deploy automatically from GitHub Actions.
- It does not store a deployer key in GitHub or in this repository.
- It does not create a mainnet deployment, use canonical Circle USDC, or configure x402.
- It does not establish a public agent endpoint or production VC resolver.
