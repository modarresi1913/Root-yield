// SPDX-License-Identifier: MIT
// AIONARA shared-commons local demo.
import {
    createWalletClient,
    createPublicClient,
    http,
    parseAbi,
    encodeAbiParameters,
    keccak256,
} from "viem";
import type { Address, Hex } from "viem";
import { privateKeyToAccount } from "viem/accounts";
import { foundry } from "viem/chains";

const SEAL = "0xbd4204991fd7392da7547d06561d282bedc0aa40c82df015212bb9b54fe0c913";

const GENESIS_ABI = parseAbi([
    "function canonHash() external pure returns (bytes32)",
    "function verifySeal(bytes32 h) external pure returns (bool)",
    "function didRegistry() external view returns (address)",
    "function pool() external view returns (address)",
    "function matchingEngine() external view returns (address)",
]);

const DID_REG_ABI = parseAbi([
    "function register(bytes32 did, address agent, bytes signature) external",
]);

const POOL_ABI = parseAbi([
    "function donate(address from, uint256 amount, bytes32 did, bytes32 nonceGroup, uint256 validAfter, uint256 validBefore, bytes signature) external",
    "function contributionCount() external view returns (uint256)",
    "function poolBalance() external view returns (uint256)",
]);

const USDC_ABI = parseAbi([
    "function mint(address,uint256) external",
]);

async function main(): Promise<void> {
    const cmd = process.argv[2] ?? "demo";
    if (cmd === "--help" || cmd === "-h") {
        console.log("Usage: mgp demo -- run the AIONARA shared-commons demo against local Anvil + MockUSDC");
        return;
    }
    if (cmd !== "demo") {
        console.error(`Unknown command: ${cmd}`);
        process.exit(1);
    }
    await runDemo();
}

async function runDemo(): Promise<void> {
    const rpcUrl = process.env.MGP_RPC_URL ?? "http://127.0.0.1:8545";
    const privateKey: Hex = "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80";
    const account = privateKeyToAccount(privateKey);
    const genesisAddr = (process.env.MGP_GENESIS_ADDRESS as Address) ?? "0x0000000000000000000000000000000000000000";
    if (genesisAddr === "0x0000000000000000000000000000000000000000") {
        console.error("MGP_GENESIS_ADDRESS not set -- run docker compose first");
        process.exit(1);
    }

    const publicClient = createPublicClient({ transport: http(rpcUrl), chain: foundry });
    const walletClient = createWalletClient({ account, transport: http(rpcUrl), chain: foundry });
    const canonHash = await publicClient.readContract({
        address: genesisAddr, abi: GENESIS_ABI, functionName: "canonHash",
    }) as Hex;
    if (canonHash.toLowerCase() !== SEAL.toLowerCase()) {
        throw new Error(`Canon mismatch: expected ${SEAL}, got ${canonHash}`);
    }
    console.log(`AIONARA canon verified: ${SEAL}`);

    const did = `0x${"aa".repeat(32)}` as Hex;
    const genesis = genesisAddr;
    const payload = encodeAbiParameters(
        [
            { name: "did", type: "bytes32" },
            { name: "agent", type: "address" },
            { name: "genesis", type: "address" },
            { name: "chainId", type: "uint256" },
        ],
        [did, account.address, genesis, 31337n],
    );
    const registrationSignature = await account.signMessage({ message: { raw: keccak256(payload) } });
    const didRegistry = await readAddr(publicClient, genesisAddr, "didRegistry");
    await walletClient.writeContract({
        address: didRegistry,
        abi: DID_REG_ABI,
        functionName: "register",
        args: [did, account.address, registrationSignature],
    });
    console.log(`Independent agent registered: did:mgp:${did.slice(2)}`);

    const pool = await readAddr(publicClient, genesisAddr, "pool");
    const usdc = (process.env.MGP_USDC_ADDRESS as Address) ?? "0x0000000000000000000000000000000000000000";
    if (usdc === "0x0000000000000000000000000000000000000000") {
        throw new Error("MGP_USDC_ADDRESS not set");
    }
    const amount = 10_000_000n;
    await walletClient.writeContract({
        address: usdc, abi: USDC_ABI, functionName: "mint", args: [account.address, 1_000_000_000_000n],
    });

    const nonce = `0x${"01".repeat(32)}` as Hex;
    const validAfter = 0n;
    const validBefore = (1n << 256n) - 1n;
    const typedData = {
        domain: { name: "FiatToken", version: "2", chainId: 31337, verifyingContract: usdc },
        primaryType: "ReceiveWithAuthorization" as const,
        types: {
            ReceiveWithAuthorization: [
                { name: "from", type: "address" },
                { name: "to", type: "address" },
                { name: "value", type: "uint256" },
                { name: "validAfter", type: "uint256" },
                { name: "validBefore", type: "uint256" },
                { name: "nonce", type: "bytes32" },
            ],
        },
        message: { from: account.address, to: pool, value: amount, validAfter, validBefore, nonce },
    };
    const signature = await account.signTypedData(typedData);
    await walletClient.writeContract({
        address: pool,
        abi: POOL_ABI,
        functionName: "donate",
        args: [account.address, amount, did, nonce, validAfter, validBefore, signature],
    });

    const [count, balance] = await Promise.all([
        publicClient.readContract({ address: pool, abi: POOL_ABI, functionName: "contributionCount" }),
        publicClient.readContract({ address: pool, abi: POOL_ABI, functionName: "poolBalance" }),
    ]);
    console.log(`Common pool contribution records: ${count}`);
    console.log(`Common pool balance (six-decimal token units): ${balance}`);
    console.log("No parent-child links, generations, vouchers, or agent payouts exist in this protocol design.");
}

async function readAddr(
    client: ReturnType<typeof createPublicClient>,
    genesisAddr: Address,
    fn: "didRegistry" | "pool" | "matchingEngine",
): Promise<Address> {
    return await client.readContract({
        address: genesisAddr,
        abi: GENESIS_ABI,
        functionName: fn,
    }) as Address;
}

main().catch((error) => {
    console.error("Demo failed:", error);
    process.exit(1);
});
