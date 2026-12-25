# Base Sepolia deployment procedure

**Status: PARTIAL EVIDENCE — FULL DEPLOYMENT NOT YET RECORDED.** The repository's `seal-consistency` GitHub Actions workflow has a configured `MGP_GENESIS_ADDRESS` and its Base Sepolia on-chain seal check passed. This proves that a Genesis contract at the configured address returns the expected canon seal. It does **not** by itself prove that DIDRegistry, LineagePool, MatchingEngine, VoucherRedeem, or the pool token are deployed and correctly wired. The address and complete deployment artifact are not yet published in the repository.

## First: inspect the existing Genesis deployment

**Do not deploy a second stack until this inspection is complete.** The public contract address is stored in the repository's GitHub Actions secret `MGP_GENESIS_ADDRESS`; the secret value itself is not visible to this assistant. Retrieve the public address from the repository settings and run:

```bash
export SEPOLIA_RPC_URL=https://sepolia.base.org
export MGP_GENESIS_ADDRESS=0x<EXISTING_PUBLIC_GENESIS_ADDRESS>
cast chain-id --rpc-url "$SEPOLIA_RPC_URL"
cast call "$MGP_GENESIS_ADDRESS" "didRegistry()(address)" --rpc-url "$SEPOLIA_RPC_URL"
cast call "$MGP_GENESIS_ADDRESS" "pool()(address)" --rpc-url "$SEPOLIA_RPC_URL"
cast call "$MGP_GENESIS_ADDRESS" "matchingEngine()(address)" --rpc-url "$SEPOLIA_RPC_URL"
cast call "$MGP_GENESIS_ADDRESS" "voucherRedeem()(address)" --rpc-url "$SEPOLIA_RPC_URL"
cast call "$MGP_GENESIS_ADDRESS" "canonHash()(bytes32)" --rpc-url "$SEPOLIA_RPC_URL"
```

For every returned address, confirm nonzero bytecode with `cast code`. Then read `LineagePool.usdc()` and the token metadata/domain separator. If all five contracts and the token are already deployed and correctly wired, build the deployment artifact from those existing addresses; do not redeploy. If the Genesis getters are zero or any dependency is missing, stop and decide whether a fresh complete deployment is required. Because Genesis stores the other contract addresses immutably, a partially wired Genesis cannot be repaired in place.

## Preconditions for a new deployment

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

Whether reusing the existing deployment or making a fresh one, do not copy addresses into `.well-known/aionara.json` merely because a script completed. First:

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
