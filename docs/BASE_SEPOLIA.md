# Base Sepolia deployment procedure

**Status: NOT DEPLOYED.** This document prepares a controlled testnet deployment; it is not evidence that contracts exist on Base Sepolia.

## Preconditions

1. Use a fresh, disposable deployer wallet created specifically for Base Sepolia. Do not reuse the wallet holding mainnet assets.
2. Fund it with Base Sepolia test ETH from a trusted faucet.
3. Keep the private key only in your local shell or a local secret manager. Never paste it into ChatGPT, an issue, a pull request, a repository file, or a CI log.
4. Use the repository's `MockUSDC` deployment path. Do not set `USDC_ADDRESS` to Circle mainnet USDC or any guessed token address.

## Deploy

From the repository root, with Foundry and `jq` installed. This wrapper preserves the existing Base Mainnet address file even if deployment fails:

```bash
set -euo pipefail
mkdir -p deployments
BACKUP="$(mktemp)"
cp deployed-addresses.json "$BACKUP"
restore_mainnet_record() {
  cp "$BACKUP" deployed-addresses.json
  rm -f "$BACKUP"
  unset PRIVATE_KEY
}
trap restore_mainnet_record EXIT

export PRIVATE_KEY=0x<YOUR_DISPOSABLE_BASE_SEPOLIA_PRIVATE_KEY>
unset USDC_ADDRESS
forge script script/Deploy.s.sol \
  --rpc-url https://sepolia.base.org \
  --broadcast \
  --private-key "$PRIVATE_KEY"
DEPLOYER="$(cast wallet address --private-key "$PRIVATE_KEY")"
jq --arg deployer "$DEPLOYER" \
  '. + {chainId:84532, network:"base-sepolia", deployer:$deployer, token:.usdc} | del(.usdc)' \
  deployed-addresses.json > deployments/84532.json
```

The existing Foundry script deploys MockUSDC when `USDC_ADDRESS` is unset, funds the MatchingEngine with the initial match budget, then deploys DIDRegistry, VoucherRedeem, MatchingEngine, LineagePool, and MGPGenesis. It writes its legacy output to `deployed-addresses.json`; the wrapper copies that result into `deployments/84532.json` and restores the original mainnet file on exit.

The generated testnet artifact contains chain ID, network label, deployer, contract addresses, and token address. Review it before committing or using it.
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
