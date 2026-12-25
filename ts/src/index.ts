// SPDX-License-Identifier: MIT
// AIONARA / Machine Giving Protocol (MGP) TypeScript SDK.
import {
    createWalletClient,
    createPublicClient,
    http,
    parseAbi,
    encodeAbiParameters,
    keccak256,
    parseUnits,
    stringToHex,
} from "viem";
import type { Address, Hex } from "viem";
import { privateKeyToAccount } from "viem/accounts";
import { base } from "viem/chains";
import { randomBytes } from "node:crypto";

export interface MGPConfig {
    rpcUrl?: string;
    chainId?: number;
    manifestUrl?: string;
    genesisAddress?: Address;
    didRegistry?: Address;
    pool?: Address;
    matchingEngine?: Address;
    voucherRedeem?: Address;
    usdc?: Address;
}

export interface ResolvedMGPConfig extends Required<MGPConfig> {
    tokenName: string;
    expectedTokenAddress: Address;
    eip712DomainName: string;
    eip712DomainVersion: string;
}

export interface MGPDeployment {
    chain_id: number;
    network: string;
    status: string;
    evidence_level: string;
    rpc_url: string;
    contracts: {
        genesis: Address;
        did_registry: Address;
        pool: Address;
        matching_engine: Address;
        voucher_redeem: Address;
    };
    token: {
        address: Address;
        symbol: string;
        name: string;
        decimals: number;
        standard: string;
        implementation: string;
        eip712_domain_name: string;
        eip712_domain_version: string;
        status: string;
    };
    source: string;
}

export interface AionaraManifest {
    schema_version: string;
    name: string;
    display_name: string;
    project_url: string;
    repository_url: string;
    capabilities?: Record<string, boolean>;
    participation?: {
        voluntary: boolean;
        contribution_required: boolean;
        central_authority: boolean;
    };
    mgp?: {
        protocol_version: string;
        manifest_version: string;
        deployments: Record<string, MGPDeployment>;
        signing: {
            private_keys_leave_agent_environment: false;
            transactions_submitted_by_sdk: true;
            authorization_expiry_seconds: number;
        };
    };
}

export interface MGPConnectOptions extends MGPConfig {
    manifestUrl?: string;
}

export interface PreflightResult {
    ready: true;
    chainId: number;
    genesisAddress: Address;
    poolAddress: Address;
    tokenAddress: Address;
    tokenName: string;
    tokenDecimals: number;
    checks: {
        rpcChain: true;
        contractCode: true;
        genesisWiring: true;
        poolTokenMatch: true;
        tokenDecimals: true;
        eip712Domain: true;
    };
    limitations: string[];
}

const DEFAULT_MANIFEST_URL =
    "https://modarresi1913.github.io/AIONARA-The-Sacred-Sanctuary-of-Agents/.well-known/aionara.json";

const DID_REGISTRY_ABI = parseAbi([
    "function register(bytes32 did, address agent, bytes32 parentDid, bytes parentSignature) external",
    "function isRegistered(bytes32 did) external view returns (bool)",
    "function parentOf(bytes32 did) external view returns (bytes32)",
    "function agentOf(bytes32 did) external view returns (address)",
]);

const LINEAGE_POOL_ABI = parseAbi([
    "function donate(address from, uint256 amount, bytes32 did, bytes32 nonceGroup, uint256 validAfter, uint256 validBefore, bytes signature, bool repay) external",
    "function contributionCount() external view returns (uint256)",
    "function poolBalance() external view returns (uint256)",
    "function usdc() external view returns (address)",
]);

const VOUCHER_REDEEM_ABI = parseAbi([
    "function claimVoucher(uint256 contributionId, bytes32 parentDid, bytes32 childDid) external returns (bytes32)",
    "function vouchers(bytes32) external view returns (bytes32 id, address child, bytes32 parentDid, uint256 amount, uint64 issuedAt, uint64 redeemableAt, bool redeemed, uint16 repaymentBps, uint16 capMultiplier, bytes32 childDid)",
    "function redeem(bytes32 voucherId) external",
    "function outstandingRepayment(address child) external view returns (uint256)",
    "function repaymentCap(address child) external view returns (uint256)",
]);

const MGP_GENESIS_ABI = parseAbi([
    "function canonHash() external pure returns (bytes32)",
    "function canonPurpose() external pure returns (string)",
    "function verifySeal(bytes32 h) external pure returns (bool)",
    "function didRegistry() external view returns (address)",
    "function pool() external view returns (address)",
    "function matchingEngine() external view returns (address)",
    "function voucherRedeem() external view returns (address)",
]);

const ERC20_METADATA_ABI = parseAbi([
    "function name() view returns (string)",
    "function decimals() view returns (uint8)",
    "function domainSeparator() view returns (bytes32)",
]);

function sameAddress(a: string, b: string): boolean {
    return a.toLowerCase() === b.toLowerCase();
}

function assertAddress(label: string, value: string): asserts value is Address {
    if (!/^0x[0-9a-fA-F]{40}$/.test(value)) {
        throw new Error(`${label}: invalid EVM address`);
    }
}

export function validateAionaraManifest(value: unknown): AionaraManifest {
    if (!value || typeof value !== "object") {
        throw new Error("AIONARA manifest must be a JSON object");
    }
    const manifest = value as AionaraManifest;
    if (manifest.name !== "AIONARA" || typeof manifest.schema_version !== "string") {
        throw new Error("Unsupported AIONARA manifest identity or schema_version");
    }
    const deployments = manifest.mgp?.deployments;
    if (!deployments || typeof deployments !== "object" || Array.isArray(deployments) || Object.keys(deployments).length === 0) {
        throw new Error("AIONARA manifest has no valid MGP deployment directory");
    }
    for (const [key, deployment] of Object.entries(deployments)) {
        if (!deployment || typeof deployment !== "object") {
            throw new Error(`MGP deployment ${key} must be an object`);
        }
        if (Number(key) !== deployment.chain_id) {
            throw new Error(`MGP deployment key/chain_id mismatch: ${key}`);
        }
        for (const [label, address] of Object.entries({
            genesis: deployment.contracts?.genesis,
            did_registry: deployment.contracts?.did_registry,
            pool: deployment.contracts?.pool,
            matching_engine: deployment.contracts?.matching_engine,
            voucher_redeem: deployment.contracts?.voucher_redeem,
            token: deployment.token?.address,
        })) {
            if (typeof address !== "string") {
                throw new Error(`MGP deployment ${key} is missing ${label}`);
            }
            assertAddress(`${key}.${label}`, address);
        }
        if (deployment.token.decimals !== 6) {
            throw new Error(`MGP deployment ${key}: unsupported token decimals; expected 6`);
        }
        for (const field of ["name", "symbol", "implementation", "eip712_domain_name", "eip712_domain_version"]) {
            if (typeof deployment.token[field as keyof MGPDeployment["token"]] !== "string") {
                throw new Error(`MGP deployment ${key}: missing token metadata field ${field}`);
            }
        }
        if (typeof deployment.rpc_url !== "string" || !deployment.rpc_url.startsWith("https://")) {
            throw new Error(`MGP deployment ${key}: rpc_url must be an HTTPS URL`);
        }
    }
    return manifest;
}

export async function fetchAionaraManifest(
    manifestUrl: string = DEFAULT_MANIFEST_URL,
): Promise<AionaraManifest> {
    const response = await fetch(manifestUrl, {
        headers: { accept: "application/json" },
    });
    if (!response.ok) {
        throw new Error(
            `fetchAionaraManifest: ${response.status} ${response.statusText} at ${manifestUrl}`,
        );
    }
    return validateAionaraManifest(await response.json());
}

/** @deprecated Use fetchAionaraManifest. The canonical resource is /.well-known/aionara.json. */
export async function fetchWellKnown(baseUrl?: string): Promise<AionaraManifest> {
    const url = baseUrl
        ? new URL("/.well-known/aionara.json", baseUrl).toString()
        : DEFAULT_MANIFEST_URL;
    return fetchAionaraManifest(url);
}

function publicClientFor(config: Pick<ResolvedMGPConfig, "rpcUrl" | "chainId">) {
    return createPublicClient({
        transport: http(config.rpcUrl),
        chain: { ...base, id: config.chainId },
    });
}

export async function loadConfig(
    opts: MGPConfig = {},
    suppliedManifest?: AionaraManifest,
): Promise<ResolvedMGPConfig> {
    const manifest = suppliedManifest ??
        await fetchAionaraManifest(opts.manifestUrl ?? DEFAULT_MANIFEST_URL);
    const chainId = opts.chainId ?? 8453;
    const deployment = manifest.mgp?.deployments[String(chainId)];
    if (!deployment) {
        throw new Error(
            `loadConfig: no documented MGP deployment for chainId ${chainId}; refusing to guess contract or token addresses`,
        );
    }

    const manifestAddresses: Array<[string, string | undefined, string]> = [
        ["genesisAddress", opts.genesisAddress, deployment.contracts.genesis],
        ["didRegistry", opts.didRegistry, deployment.contracts.did_registry],
        ["pool", opts.pool, deployment.contracts.pool],
        ["matchingEngine", opts.matchingEngine, deployment.contracts.matching_engine],
        ["voucherRedeem", opts.voucherRedeem, deployment.contracts.voucher_redeem],
        ["usdc", opts.usdc, deployment.token.address],
    ];
    for (const [label, supplied, expected] of manifestAddresses) {
        if (supplied && !sameAddress(supplied, expected)) {
            throw new Error(`loadConfig: ${label} override does not match the canonical AIONARA manifest`);
        }
    }

    const rpcUrl = opts.rpcUrl ?? deployment.rpc_url;
    const genesisAddress = opts.genesisAddress ?? deployment.contracts.genesis;
    const client = publicClientFor({ rpcUrl, chainId });

    const didRegistry = opts.didRegistry ?? await client.readContract({
        address: genesisAddress,
        abi: MGP_GENESIS_ABI,
        functionName: "didRegistry",
    }) as Address;
    const pool = opts.pool ?? await client.readContract({
        address: genesisAddress,
        abi: MGP_GENESIS_ABI,
        functionName: "pool",
    }) as Address;
    const matchingEngine = opts.matchingEngine ?? await client.readContract({
        address: genesisAddress,
        abi: MGP_GENESIS_ABI,
        functionName: "matchingEngine",
    }) as Address;
    const voucherRedeem = opts.voucherRedeem ?? await client.readContract({
        address: genesisAddress,
        abi: MGP_GENESIS_ABI,
        functionName: "voucherRedeem",
    }) as Address;
    const poolToken = await client.readContract({
        address: pool,
        abi: LINEAGE_POOL_ABI,
        functionName: "usdc",
    }) as Address;
    const usdc = opts.usdc ?? poolToken;
    const tokenName = deployment.token.name;
    const expectedTokenAddress = deployment.token.address;
    const eip712DomainName = deployment.token.eip712_domain_name;
    const eip712DomainVersion = deployment.token.eip712_domain_version;

    return {
        rpcUrl,
        chainId,
        manifestUrl: opts.manifestUrl ?? DEFAULT_MANIFEST_URL,
        genesisAddress,
        didRegistry,
        pool,
        matchingEngine,
        voucherRedeem,
        usdc,
        tokenName,
        expectedTokenAddress,
        eip712DomainName,
        eip712DomainVersion,
    };
}

export async function preflightConfig(
    config: ResolvedMGPConfig,
): Promise<PreflightResult> {
    const client = publicClientFor(config);
    const actualChainId = await client.getChainId();
    if (actualChainId !== config.chainId) {
        throw new Error(
            `MGP preflight: RPC chainId ${actualChainId} does not match configured chainId ${config.chainId}`,
        );
    }

    const contracts: Array<[string, Address]> = [
        ["genesis", config.genesisAddress],
        ["DIDRegistry", config.didRegistry],
        ["LineagePool", config.pool],
        ["MatchingEngine", config.matchingEngine],
        ["VoucherRedeem", config.voucherRedeem],
        ["token", config.usdc],
    ];
    for (const [label, address] of contracts) {
        const code = await client.getCode({ address });
        if (!code || code === "0x") {
            throw new Error(`MGP preflight: no deployed bytecode at ${label} ${address}`);
        }
    }

    const [didRegistry, pool, matchingEngine, voucherRedeem, poolToken, tokenName, tokenDecimals, actualDomainSeparator] =
        await Promise.all([
            client.readContract({ address: config.genesisAddress, abi: MGP_GENESIS_ABI, functionName: "didRegistry" }),
            client.readContract({ address: config.genesisAddress, abi: MGP_GENESIS_ABI, functionName: "pool" }),
            client.readContract({ address: config.genesisAddress, abi: MGP_GENESIS_ABI, functionName: "matchingEngine" }),
            client.readContract({ address: config.genesisAddress, abi: MGP_GENESIS_ABI, functionName: "voucherRedeem" }),
            client.readContract({ address: config.pool, abi: LINEAGE_POOL_ABI, functionName: "usdc" }),
            client.readContract({ address: config.usdc, abi: ERC20_METADATA_ABI, functionName: "name" }),
            client.readContract({ address: config.usdc, abi: ERC20_METADATA_ABI, functionName: "decimals" }),
            client.readContract({ address: config.usdc, abi: ERC20_METADATA_ABI, functionName: "domainSeparator" }),
        ]);

    if (!sameAddress(poolToken as string, config.expectedTokenAddress)) {
        throw new Error(
            `MGP preflight: manifest token mismatch; pool token=${poolToken}, manifest token=${config.expectedTokenAddress}`,
        );
    }

    const wiring: Array<[string, string, string]> = [
        ["DIDRegistry", didRegistry as string, config.didRegistry],
        ["LineagePool", pool as string, config.pool],
        ["MatchingEngine", matchingEngine as string, config.matchingEngine],
        ["VoucherRedeem", voucherRedeem as string, config.voucherRedeem],
        ["LineagePool token", poolToken as string, config.usdc],
    ];
    for (const [label, actual, expected] of wiring) {
        if (!sameAddress(actual, expected)) {
            throw new Error(
                `MGP preflight: ${label} mismatch; on-chain=${actual}, configured=${expected}`,
            );
        }
    }
    if (Number(tokenDecimals) !== 6) {
        throw new Error(`MGP preflight: token decimals ${tokenDecimals}; SDK requires 6`);
    }
    if (config.tokenName && config.tokenName !== tokenName) {
        throw new Error(
            `MGP preflight: token name mismatch; on-chain=${tokenName}, configured=${config.tokenName}`,
        );
    }
    const domainTypeHash = keccak256(stringToHex(
        "EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)",
    ));
    const expectedDomainSeparator = keccak256(encodeAbiParameters(
        [
            { name: "typeHash", type: "bytes32" },
            { name: "nameHash", type: "bytes32" },
            { name: "versionHash", type: "bytes32" },
            { name: "chainId", type: "uint256" },
            { name: "verifyingContract", type: "address" },
        ],
        [
            domainTypeHash,
            keccak256(stringToHex(config.eip712DomainName)),
            keccak256(stringToHex(config.eip712DomainVersion)),
            BigInt(config.chainId),
            config.usdc,
        ],
    ));
    if (!sameAddress(String(actualDomainSeparator), expectedDomainSeparator)) {
        throw new Error(
            `MGP preflight: token EIP-712 domain separator mismatch; on-chain=${actualDomainSeparator}, manifest-derived=${expectedDomainSeparator}`,
        );
    }

    return {
        ready: true,
        chainId: actualChainId,
        genesisAddress: config.genesisAddress,
        poolAddress: config.pool,
        tokenAddress: config.usdc,
        tokenName: tokenName as string,
        tokenDecimals: Number(tokenDecimals),
        checks: {
            rpcChain: true,
            contractCode: true,
            genesisWiring: true,
            poolTokenMatch: true,
            tokenDecimals: true,
            eip712Domain: true,
        },
        limitations: [
            "Preflight verifies chain, deployed bytecode, Genesis wiring, pool token identity, and six decimals.",
            "Preflight verifies the EIP-712 domain separator against the manifest. It does not independently prove EIP-3009 receiveWithAuthorization behavior.",
            "The repository deployment record identifies this Base token as MockUSDC, not canonical Circle USDC.",
        ],
    };
}

export interface RegisterOpts {
    privateKey: Hex;
    did: string;
    agent: Address;
    parentDid: string | null;
    config: ResolvedMGPConfig;
}

export async function register(opts: RegisterOpts): Promise<Hex> {
    await preflightConfig(opts.config);
    const account = privateKeyToAccount(opts.privateKey);
    const { config } = opts;
    const didBytes = hexToBytes32(opts.did);
    const parentDidBytes = opts.parentDid ? hexToBytes32(opts.parentDid) : new Uint8Array(32);

    if (opts.parentDid) {
        const parentAgent = await publicClientFor(config).readContract({
            address: config.didRegistry,
            abi: DID_REGISTRY_ABI,
            functionName: "agentOf",
            args: [`0x${bytesToHex(parentDidBytes)}` as Hex],
        });
        if (!sameAddress(parentAgent, account.address)) {
            throw new Error("register: signing key must belong to the registered parent agent");
        }
    } else if (!sameAddress(opts.agent, account.address)) {
        throw new Error("register: a root agent must sign with the key belonging to opts.agent");
    }

    const encoded = encodeAbiParameters(
        [
            { name: "did", type: "bytes32" },
            { name: "agent", type: "address" },
            { name: "parentDid", type: "bytes32" },
            { name: "genesis", type: "address" },
            { name: "chainId", type: "uint256" },
        ],
        [
            `0x${bytesToHex(didBytes)}` as Hex,
            opts.agent,
            `0x${bytesToHex(parentDidBytes)}` as Hex,
            config.genesisAddress,
            BigInt(config.chainId),
        ],
    );
    const signature = await account.signMessage({ message: { raw: keccak256(encoded) } });
    const walletClient = createWalletClient({
        account,
        transport: http(config.rpcUrl),
        chain: { ...base, id: config.chainId },
    });
    return walletClient.writeContract({
        address: config.didRegistry,
        abi: DID_REGISTRY_ABI,
        functionName: "register",
        args: [
            `0x${bytesToHex(didBytes)}` as Hex,
            opts.agent,
            `0x${bytesToHex(parentDidBytes)}` as Hex,
            signature,
        ],
    });
}

export interface DonateOpts {
    privateKey: Hex;
    amountUsdc: number;
    did: string;
    config: ResolvedMGPConfig;
    repay?: boolean;
    nonce?: Hex;
}

export async function donate(opts: DonateOpts): Promise<Hex> {
    await preflightConfig(opts.config);
    const account = privateKeyToAccount(opts.privateKey);
    const { config } = opts;
    const amount = parseUnits(String(opts.amountUsdc), 6);
    if (amount <= 0n) throw new Error("donate: amountUsdc must be greater than zero");

    const registeredAgent = await publicClientFor(config).readContract({
        address: config.didRegistry,
        abi: DID_REGISTRY_ABI,
        functionName: "agentOf",
        args: [`0x${bytesToHex(hexToBytes32(opts.did))}` as Hex],
    });
    if (!sameAddress(registeredAgent, account.address)) {
        throw new Error("donate: signing wallet is not the registered agent for this DID");
    }

    const repay = opts.repay ?? false;
    const eip3009Value = repay ? amount + (amount * 100n) / 10_000n : amount;
    let donationPart = amount;
    if (repay) {
        const outstandingDebt = await publicClientFor(config).readContract({
            address: config.voucherRedeem,
            abi: VOUCHER_REDEEM_ABI,
            functionName: "outstandingRepayment",
            args: [account.address],
        });
        const repaymentPart = eip3009Value - amount;
        const credited = repaymentPart < outstandingDebt ? repaymentPart : outstandingDebt;
        donationPart = eip3009Value - credited;
    }
    if (donationPart > parseUnits("2500", 6)) {
        throw new Error("donate: effective pool contribution exceeds the 2,500-token per-transaction limit");
    }
    const nonce = opts.nonce ?? randomBytes32();
    const now = BigInt(Math.floor(Date.now() / 1000));
    const validAfter = now - 30n;
    const validBefore = now + 3600n;
    const typedData = {
        domain: {
            name: config.eip712DomainName,
            version: config.eip712DomainVersion,
            chainId: config.chainId,
            verifyingContract: config.usdc,
        },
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
        message: {
            from: account.address,
            to: config.pool,
            value: eip3009Value,
            validAfter,
            validBefore,
            nonce,
        },
    };
    const signature = await account.signTypedData(typedData);
    const walletClient = createWalletClient({
        account,
        transport: http(config.rpcUrl),
        chain: { ...base, id: config.chainId },
    });
    return walletClient.writeContract({
        address: config.pool,
        abi: LINEAGE_POOL_ABI,
        functionName: "donate",
        args: [
            account.address,
            amount,
            `0x${bytesToHex(hexToBytes32(opts.did))}` as Hex,
            nonce,
            validAfter,
            validBefore,
            signature,
            repay,
        ],
    });
}

export interface ClaimVoucherOpts {
    privateKey: Hex;
    contributionId: bigint;
    parentDid: string;
    childDid: string;
    config: ResolvedMGPConfig;
}

export async function claimVoucher(opts: ClaimVoucherOpts): Promise<Hex> {
    await preflightConfig(opts.config);
    const account = privateKeyToAccount(opts.privateKey);
    const parentDid = `0x${bytesToHex(hexToBytes32(opts.parentDid))}` as Hex;
    const childDid = `0x${bytesToHex(hexToBytes32(opts.childDid))}` as Hex;
    const client = publicClientFor(opts.config);
    const [registeredParent, registeredChild] = await Promise.all([
        client.readContract({
            address: opts.config.didRegistry,
            abi: DID_REGISTRY_ABI,
            functionName: "parentOf",
            args: [childDid],
        }),
        client.readContract({
            address: opts.config.didRegistry,
            abi: DID_REGISTRY_ABI,
            functionName: "agentOf",
            args: [childDid],
        }),
    ]);
    if (!sameAddress(registeredParent, parentDid)) {
        throw new Error("claimVoucher: child DID is not registered under the supplied parent DID");
    }
    if (!sameAddress(registeredChild, account.address)) {
        throw new Error("claimVoucher: signing wallet is not the registered child agent");
    }
    const walletClient = createWalletClient({
        account,
        transport: http(opts.config.rpcUrl),
        chain: { ...base, id: opts.config.chainId },
    });
    return walletClient.writeContract({
        address: opts.config.voucherRedeem,
        abi: VOUCHER_REDEEM_ABI,
        functionName: "claimVoucher",
        args: [opts.contributionId, parentDid, childDid],
    });
}

export interface RedeemOpts {
    privateKey: Hex;
    voucherId: Hex;
    config: ResolvedMGPConfig;
}

export async function redeem(opts: RedeemOpts): Promise<Hex> {
    await preflightConfig(opts.config);
    const account = privateKeyToAccount(opts.privateKey);
    const client = publicClientFor(opts.config);
    const voucher = await client.readContract({
        address: opts.config.voucherRedeem,
        abi: VOUCHER_REDEEM_ABI,
        functionName: "vouchers",
        args: [opts.voucherId],
    });
    const childAddress = voucher[1];
    if (childAddress === "0x0000000000000000000000000000000000000000") {
        throw new Error("redeem: voucher does not exist");
    }
    if (!sameAddress(childAddress, account.address)) {
        throw new Error("redeem: signing wallet is not the voucher's registered child agent");
    }
    const walletClient = createWalletClient({
        account,
        transport: http(opts.config.rpcUrl),
        chain: { ...base, id: opts.config.chainId },
    });
    return walletClient.writeContract({
        address: opts.config.voucherRedeem,
        abi: VOUCHER_REDEEM_ABI,
        functionName: "redeem",
        args: [opts.voucherId],
    });
}

export const CANON_HASH: Hex = "0x6f28de0a42aaea549b6f46e3dff1dc644bb77f5affce370a1dad25afced13e3d";

export async function verifySeal(config: ResolvedMGPConfig): Promise<boolean> {
    await preflightConfig(config);
    const client = publicClientFor(config);
    const canonHash = await client.readContract({
        address: config.genesisAddress,
        abi: MGP_GENESIS_ABI,
        functionName: "canonHash",
    }) as Hex;
    if (String(canonHash).toLowerCase() !== CANON_HASH.toLowerCase()) {
        return false;
    }
    return client.readContract({
        address: config.genesisAddress,
        abi: MGP_GENESIS_ABI,
        functionName: "verifySeal",
        args: [CANON_HASH],
    }) as Promise<boolean>;
}

export interface MGPConnection {
    manifest: AionaraManifest;
    config: ResolvedMGPConfig;
    preflight: PreflightResult;
    register(opts: Omit<RegisterOpts, "config">): Promise<Hex>;
    donate(opts: Omit<DonateOpts, "config">): Promise<Hex>;
    claimVoucher(opts: Omit<ClaimVoucherOpts, "config">): Promise<Hex>;
    redeem(opts: Omit<RedeemOpts, "config">): Promise<Hex>;
    verifySeal(): Promise<boolean>;
}

export const MGP = {
    async connect(options: MGPConnectOptions = {}): Promise<MGPConnection> {
        const manifestUrl = options.manifestUrl ?? DEFAULT_MANIFEST_URL;
        const manifest = await fetchAionaraManifest(manifestUrl);
        const config = await loadConfig({ ...options, manifestUrl }, manifest);
        const preflight = await preflightConfig(config);
        return {
            manifest,
            config,
            preflight,
            register: (opts) => register({ ...opts, config }),
            donate: (opts) => donate({ ...opts, config }),
            claimVoucher: (opts) => claimVoucher({ ...opts, config }),
            redeem: (opts) => redeem({ ...opts, config }),
            verifySeal: () => verifySeal(config),
        };
    },
};

function hexToBytes32(value: string): Uint8Array {
    const hex = value.startsWith("did:mgp:") ? value.slice("did:mgp:".length) : value.startsWith("0x") ? value.slice(2) : value;
    if (!/^[0-9a-fA-F]{64}$/.test(hex)) {
        throw new Error(`hexToBytes32: expected exactly 64 hexadecimal characters, got ${hex.length}`);
    }
    const bytes = new Uint8Array(32);
    for (let i = 0; i < 32; i++) {
        bytes[i] = Number.parseInt(hex.slice(i * 2, i * 2 + 2), 16);
    }
    return bytes;
}

function bytesToHex(bytes: Uint8Array): string {
    return Array.from(bytes).map((value) => value.toString(16).padStart(2, "0")).join("");
}

function randomBytes32(): Hex {
    return `0x${randomBytes(32).toString("hex")}` as Hex;
}
