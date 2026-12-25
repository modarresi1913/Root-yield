import { readFile } from "node:fs/promises";
import test from "node:test";
import assert from "node:assert/strict";
import { CANON_HASH, validateAionaraManifest } from "../dist/src/index.js";
import { keccak256, stringToHex } from "viem";

const address = (digit) => `0x${digit.repeat(40)}`;
const validManifest = () => ({
    schema_version: "1.1",
    name: "AIONARA",
    mgp: {
        deployments: {
            "8453": {
                chain_id: 8453,
                network: "base-mainnet",
                status: "documented_mock_token_deployment",
                evidence_level: "repository_documented_not_independently_verified",
                rpc_url: "https://mainnet.base.org",
                contracts: {
                    genesis: address("1"),
                    did_registry: address("2"),
                    pool: address("3"),
                    matching_engine: address("4"),
                    voucher_redeem: address("5"),
                },
                token: {
                    address: address("6"),
                    symbol: "USDC",
                    name: "USD Coin",
                    decimals: 6,
                    standard: "ERC-20",
                    implementation: "MockUSDC",
                    eip712_domain_name: "FiatToken",
                    eip712_domain_version: "2",
                    status: "mock_token",
                },
                source: "https://example.org/deployments",
            },
        },
    },
});

test("accepts a structurally valid AIONARA deployment manifest", () => {
    const manifest = validateAionaraManifest(validManifest());
    assert.equal(manifest.name, "AIONARA");
    assert.equal(manifest.mgp.deployments["8453"].token.symbol, "USDC");
});

test("rejects a deployment whose chain key disagrees with chain_id", () => {
    const manifest = validManifest();
    manifest.mgp.deployments["8453"].chain_id = 1;
    assert.throws(() => validateAionaraManifest(manifest), /key\/chain_id mismatch/);
});

test("rejects malformed contract and token addresses", () => {
    const manifest = validManifest();
    manifest.mgp.deployments["8453"].contracts.pool = "0x1234";
    assert.throws(() => validateAionaraManifest(manifest), /pool: invalid EVM address/);
});

test("rejects token decimals incompatible with the SDK's six-decimal amounts", () => {
    const manifest = validManifest();
    manifest.mgp.deployments["8453"].token.decimals = 18;
    assert.throws(() => validateAionaraManifest(manifest), /unsupported token decimals/);
});

test("rejects non-AIONARA or legacy manifests instead of guessing deployment data", () => {
    assert.throws(() => validateAionaraManifest({ protocol: "machine-giving/1.0" }), /identity or schema_version/);
    assert.throws(() => validateAionaraManifest({ name: "AIONARA", schema_version: "1.0" }), /no valid MGP deployment directory/);
});

test("repository canonical manifest and compatibility alias are valid and identical", async () => {
    const canonical = JSON.parse(await readFile("../.well-known/aionara.json", "utf8"));
    const alias = JSON.parse(await readFile("../.well-known/agent-manifest.json", "utf8"));
    assert.deepEqual(alias, canonical);
    assert.equal(validateAionaraManifest(canonical).mgp.deployments["8453"].token.implementation, "MockUSDC");
    assert.equal(canonical.mgp.deployments["8453"].token.eip712_domain_name, "FiatToken");
});


test("SDK canonical seal matches the immutable canon source", async () => {
    const canon = await readFile("../canon/canon.txt", "utf8");
    assert.equal(keccak256(stringToHex(canon)), CANON_HASH);
});
