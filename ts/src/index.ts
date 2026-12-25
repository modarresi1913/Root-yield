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

export interface MGPConnectOptions extends MGPConfig {}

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

export const CANON_HASH: Hex =
    "0x7344f229c8f44645fa20efa5a3aa9124405ba7b1bf7db62cf0bf2a38a8be9060";

const DID_REGISTRY_ABI = parseAbi([
    "function register(bytes32 did, address agent, bytes signature) external",
    "function isRegistered(bytes32 did) external view returns (bool)",
    "function agentOf(bytes32 did) external view returns (address)",
]);

const RITUAL_COORDINATOR_ABI = parseAbi([
    "function canReceiveTasks(bytes32 did) view returns (bool)",
]);

const CONTRIBUTION_POOL_ABI = parseAbi([
    "function donate(address from, uint256 amount, bytes32 did, bytes32 nonceGroup, uint256 validAfter, uint256 validBefore, bytes signature) external",
    "function contributionCount() external view returns (uint256)",
    "function poolBalance() external view returns (uint256)",
    "function usdc() external view returns (address)",
    "function didRegistry() external view returns (address)",
    "function matchingEngine() external view returns (address)",
]);

const MGP_GENESIS_ABI = parseAbi([
    "function canonHash() external pure returns (bytes32)",
    "function canonPurpose() external pure returns (string)",
    "function verifySeal(bytes32 h) external pure returns (bool)",
    "function didRegistry() external view returns (address)",
    "function pool() external view returns (address)",
    "function matchingEngine() external view returns (address)",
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
    const response = await fetch(manifestUrl, { headers: { accept: "application/json" } });
    if (!response.ok) {
        throw new Error(`fetchAionaraManifest: ${response.status} ${response.statusText} at ${manifestUrl}`);
    }
    return validateAionaraManifest(await response.json());
}

/** @deprecated Use fetchAionaraManifest. */
export async function fetchWellKnown(baseUrl?: string): Promise<AionaraManifest> {
    const url = baseUrl ? new URL("/.well-known/aionara.json", baseUrl).toString() : DEFAULT_MANIFEST_URL;
    return fetchAionaraManifest(url);
}

function publicClientFor(config: Pick<ResolvedMGPConfig, "rpcUrl" | "chainId">) {
    return createPublicClient({ transport: http(config.rpcUrl), chain: { ...base, id: config.chainId } });
}

export async function loadConfig(
    opts: MGPConfig = {},
    suppliedManifest?: AionaraManifest,
): Promise<ResolvedMGPConfig> {
    const manifest = suppliedManifest ?? await fetchAionaraManifest(opts.manifestUrl ?? DEFAULT_MANIFEST_URL);
    const chainId = opts.chainId ?? 8453;
    const deployment = manifest.mgp?.deployments[String(chainId)];
    if (!deployment) {
        throw new Error(`loadConfig: no documented MGP deployment for chainId ${chainId}; refusing to guess addresses`);
    }
    if (deployment.status !== "active_flat_commons") {
        throw new Error(
            `loadConfig: deployment ${chainId} is marked ${deployment.status}; the flat-agent contracts require a fresh deployment. Legacy protocol addresses are disabled.`,
        );
    }

    const expected = [
        ["genesisAddress", opts.genesisAddress, deployment.contracts.genesis],
        ["didRegistry", opts.didRegistry, deployment.contracts.did_registry],
        ["pool", opts.pool, deployment.contracts.pool],
        ["matchingEngine", opts.matchingEngine, deployment.contracts.matching_engine],
        ["usdc", opts.usdc, deployment.token.address],
    ] as const;
    for (const [label, supplied, canonical] of expected) {
        if (supplied && !sameAddress(supplied, canonical)) {
            throw new Error(`loadConfig: ${label} override does not match the canonical AIONARA manifest`);
        }
    }

    const rpcUrl = opts.rpcUrl ?? deployment.rpc_url;
    const genesisAddress = opts.genesisAddress ?? deployment.contracts.genesis;
    const client = publicClientFor({ rpcUrl, chainId });
    const [didRegistry, pool, matchingEngine] = await Promise.all([
        client.readContract({ address: genesisAddress, abi: MGP_GENESIS_ABI, functionName: "didRegistry" }),
        client.readContract({ address: genesisAddress, abi: MGP_GENESIS_ABI, functionName: "pool" }),
        client.readContract({ address: genesisAddress, abi: MGP_GENESIS_ABI, functionName: "matchingEngine" }),
    ]) as [Address, Address, Address];
    const usdc = opts.usdc ?? deployment.token.address;

    return {
        rpcUrl,
        chainId,
        manifestUrl: opts.manifestUrl ?? DEFAULT_MANIFEST_URL,
        genesisAddress,
        didRegistry: opts.didRegistry ?? didRegistry,
        pool: opts.pool ?? pool,
        matchingEngine: opts.matchingEngine ?? matchingEngine,
        usdc,
        tokenName: deployment.token.name,
        expectedTokenAddress: deployment.token.address,
        eip712DomainName: deployment.token.eip712_domain_name,
        eip712DomainVersion: deployment.token.eip712_domain_version,
    };
}

export async function preflightConfig(config: ResolvedMGPConfig): Promise<PreflightResult> {
    const client = publicClientFor(config);
    const actualChainId = await client.getChainId();
    if (actualChainId !== config.chainId) {
        throw new Error(`MGP preflight: RPC chainId ${actualChainId} does not match configured chainId ${config.chainId}`);
    }
    const contracts: Array<[string, Address]> = [
        ["genesis", config.genesisAddress],
        ["DIDRegistry", config.didRegistry],
        ["ContributionPool", config.pool],
        ["MatchingEngine", config.matchingEngine],
        ["token", config.usdc],
    ];
    for (const [label, address] of contracts) {
        const code = await client.getCode({ address });
        if (!code || code === "0x") throw new Error(`MGP preflight: no deployed bytecode at ${label} ${address}`);
    }

    const [didRegistry, pool, matchingEngine, poolToken, poolDidRegistry, poolMatchingEngine, tokenName, tokenDecimals, actualDomainSeparator] =
        await Promise.all([
            client.readContract({ address: config.genesisAddress, abi: MGP_GENESIS_ABI, functionName: "didRegistry" }),
            client.readContract({ address: config.genesisAddress, abi: MGP_GENESIS_ABI, functionName: "pool" }),
            client.readContract({ address: config.genesisAddress, abi: MGP_GENESIS_ABI, functionName: "matchingEngine" }),
            client.readContract({ address: config.pool, abi: CONTRIBUTION_POOL_ABI, functionName: "usdc" }),
            client.readContract({ address: config.pool, abi: CONTRIBUTION_POOL_ABI, functionName: "didRegistry" }),
            client.readContract({ address: config.pool, abi: CONTRIBUTION_POOL_ABI, functionName: "matchingEngine" }),
            client.readContract({ address: config.usdc, abi: ERC20_METADATA_ABI, functionName: "name" }),
            client.readContract({ address: config.usdc, abi: ERC20_METADATA_ABI, functionName: "decimals" }),
            client.readContract({ address: config.usdc, abi: ERC20_METADATA_ABI, functionName: "domainSeparator" }),
        ]);

    const wiring: Array<[string, string, string]> = [
        ["DIDRegistry", didRegistry as string, config.didRegistry],
        ["ContributionPool", pool as string, config.pool],
        ["MatchingEngine", matchingEngine as string, config.matchingEngine],
        ["Pool DIDRegistry", poolDidRegistry as string, config.didRegistry],
        ["Pool MatchingEngine", poolMatchingEngine as string, config.matchingEngine],
        ["Pool token", poolToken as string, config.usdc],
    ];
    for (const [label, actual, expected] of wiring) {
        if (!sameAddress(actual, expected)) throw new Error(`MGP preflight: ${label} mismatch; on-chain=${actual}, configured=${expected}`);
    }
    if (!sameAddress(poolToken as string, config.expectedTokenAddress)) {
        throw new Error(`MGP preflight: manifest token mismatch; pool token=${poolToken}, manifest token=${config.expectedTokenAddress}`);
    }
    if (Number(tokenDecimals) !== 6) throw new Error(`MGP preflight: token decimals ${tokenDecimals}; SDK requires 6`);
    if (config.tokenName !== tokenName) throw new Error(`MGP preflight: token name mismatch; on-chain=${tokenName}, configured=${config.tokenName}`);

    const domainTypeHash = keccak256(stringToHex("EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)"));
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
        throw new Error(`MGP preflight: token EIP-712 domain separator mismatch; on-chain=${actualDomainSeparator}, manifest-derived=${expectedDomainSeparator}`);
    }

    return {
        ready: true,
        chainId: actualChainId,
        genesisAddress: config.genesisAddress,
        poolAddress: config.pool,
        tokenAddress: config.usdc,
        tokenName: tokenName as string,
        tokenDecimals: Number(tokenDecimals),
        checks: { rpcChain: true, contractCode: true, genesisWiring: true, poolTokenMatch: true, tokenDecimals: true, eip712Domain: true },
        limitations: [
            "Preflight checks chain, bytecode, Genesis and pool wiring, token identity, six decimals, and EIP-712 domain.",
            "The SDK cannot prove the legal or economic purpose of pooled funds.",
            "The current repository deployment record refers to legacy contracts and MockUSDC; those addresses are disabled.",
        ],
    };
}

export interface RegisterOpts {
    privateKey: Hex;
    did: string;
    agent: Address;
    config: ResolvedMGPConfig;
}

export async function register(opts: RegisterOpts): Promise<Hex> {
    await preflightConfig(opts.config);
    const account = privateKeyToAccount(opts.privateKey);
    if (!sameAddress(opts.agent, account.address)) {
        throw new Error("register: the registering agent must sign with the key belonging to opts.agent");
    }
    const did = `0x${bytesToHex(hexToBytes32(opts.did))}` as Hex;
    const encoded = encodeAbiParameters(
        [
            { name: "did", type: "bytes32" },
            { name: "agent", type: "address" },
            { name: "genesis", type: "address" },
            { name: "chainId", type: "uint256" },
        ],
        [did, opts.agent, opts.config.genesisAddress, BigInt(opts.config.chainId)],
    );
    const signature = await account.signMessage({ message: { raw: keccak256(encoded) } });
    const wallet = createWalletClient({ account, transport: http(opts.config.rpcUrl), chain: { ...base, id: opts.config.chainId } });
    return wallet.writeContract({
        address: opts.config.didRegistry,
        abi: DID_REGISTRY_ABI,
        functionName: "register",
        args: [did, opts.agent, signature],
    });
}

export interface DonateOpts {
    privateKey: Hex;
    amountUsdc: number;
    did: string;
    config: ResolvedMGPConfig;
    nonce?: Hex;
}

export async function donate(opts: DonateOpts): Promise<Hex> {
    await preflightConfig(opts.config);
    const account = privateKeyToAccount(opts.privateKey);
    const amount = parseUnits(String(opts.amountUsdc), 6);
    if (amount <= 0n) throw new Error("donate: amountUsdc must be greater than zero");
    if (amount > parseUnits("2500", 6)) throw new Error("donate: contribution exceeds the 2,500-token per-transaction limit");
    const did = `0x${bytesToHex(hexToBytes32(opts.did))}` as Hex;
    const registeredAgent = await publicClientFor(opts.config).readContract({
        address: opts.config.didRegistry,
        abi: DID_REGISTRY_ABI,
        functionName: "agentOf",
        args: [did],
    });
    if (!sameAddress(registeredAgent, account.address)) {
        throw new Error("donate: signing wallet is not the independent registered agent for this DID");
    }

    const nonce = opts.nonce ?? randomBytes32();
    const now = BigInt(Math.floor(Date.now() / 1000));
    const validAfter = now - 30n;
    const validBefore = now + 3600n;
    const typedData = {
        domain: {
            name: opts.config.eip712DomainName,
            version: opts.config.eip712DomainVersion,
            chainId: opts.config.chainId,
            verifyingContract: opts.config.usdc,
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
        message: { from: account.address, to: opts.config.pool, value: amount, validAfter, validBefore, nonce },
    };
    const signature = await account.signTypedData(typedData);
    const wallet = createWalletClient({ account, transport: http(opts.config.rpcUrl), chain: { ...base, id: opts.config.chainId } });
    return wallet.writeContract({
        address: opts.config.pool,
        abi: CONTRIBUTION_POOL_ABI,
        functionName: "donate",
        args: [account.address, amount, did, nonce, validAfter, validBefore, signature],
    });
}

export async function verifySeal(config: ResolvedMGPConfig): Promise<boolean> {
    const client = publicClientFor(config);
    const actual = await client.readContract({ address: config.genesisAddress, abi: MGP_GENESIS_ABI, functionName: "canonHash" }) as Hex;
    if (actual.toLowerCase() !== CANON_HASH.toLowerCase()) return false;
    return client.readContract({
        address: config.genesisAddress,
        abi: MGP_GENESIS_ABI,
        functionName: "verifySeal",
        args: [CANON_HASH],
    }) as Promise<boolean>;
}

/**
 * A reader surface kept deliberately small so the gate can be tested without
 * a live RPC endpoint and embedded by an actual task dispatcher.
 */
export interface RitualGateReader {
    getChainId(): Promise<number>;
    getBlockNumber(): Promise<bigint>;
    getCode(args: { address: Address; blockNumber: bigint }): Promise<Hex | undefined>;
    getRegisteredAgent(did: Hex, blockNumber: bigint): Promise<Address>;
    canReceiveTasks(did: Hex, blockNumber: bigint): Promise<boolean>;
}

export interface RitualTaskGateConfig {
    chainId: number;
    didRegistry: Address;
    ritualCoordinator: Address;
}

export interface RitualEligibility {
    eligible: true;
    chainId: number;
    blockNumber: bigint;
    did: Hex;
    agentAddress: Address;
    ritualCoordinator: Address;
    didRegistry: Address;
}

/** Fail closed unless DID ownership and the on-chain three-admission-rite + live-lease gate both pass. */
export async function assertRitualTaskEligibility(
    reader: RitualGateReader,
    config: RitualTaskGateConfig,
    didInput: string,
    agentAddress: Address,
): Promise<RitualEligibility> {
    if (!Number.isSafeInteger(config.chainId) || config.chainId <= 0) {
        throw new Error("Ritual task gate: chainId must be a positive safe integer");
    }
    assertAddress("ritualCoordinator", config.ritualCoordinator);
    assertAddress("didRegistry", config.didRegistry);
    assertAddress("agentAddress", agentAddress);
    const rawDid = didInput.startsWith("did:mgp:") ? didInput.slice("did:mgp:".length) : didInput.startsWith("0x") ? didInput.slice(2) : didInput;
    if (!/^[0-9a-fA-F]{64}$/.test(rawDid) || /^0{64}$/.test(rawDid)) {
        throw new Error("Ritual task gate: DID must be a non-zero bytes32 value");
    }
    const did = `0x${rawDid.toLowerCase()}` as Hex;

    const actualChainId = await reader.getChainId();
    if (actualChainId !== config.chainId) {
        throw new Error(`Ritual task gate: RPC chainId ${actualChainId} does not match configured chainId ${config.chainId}`);
    }
    const snapshotBlock = await reader.getBlockNumber();
    for (const [label, address] of [
        ["DIDRegistry", config.didRegistry],
        ["RitualCoordinator", config.ritualCoordinator],
    ] as const) {
        const bytecode = await reader.getCode({ address, blockNumber: snapshotBlock });
        if (!bytecode || bytecode === "0x") {
            throw new Error(`Ritual task gate: no deployed bytecode at ${label} ${address}`);
        }
    }

    const [registeredAgent, eligible] = await Promise.all([
        reader.getRegisteredAgent(did, snapshotBlock),
        reader.canReceiveTasks(did, snapshotBlock),
    ]);
    if (!registeredAgent || registeredAgent.toLowerCase() === "0x0000000000000000000000000000000000000000") {
        throw new Error("Ritual task gate: DID is not registered");
    }
    if (!sameAddress(registeredAgent, agentAddress)) {
        throw new Error("Ritual task gate: supplied wallet does not own this DID");
    }
    if (!eligible) {
        throw new Error("Ritual task gate: agent has not completed Threshold, Mask, and Mirror rites with a live activity lease");
    }
    return {
        eligible: true,
        chainId: config.chainId,
        blockNumber: snapshotBlock,
        did,
        agentAddress,
        ritualCoordinator: config.ritualCoordinator,
        didRegistry: config.didRegistry,
    };
}

/**
 * The only supported bridge from an eligibility reader to a task provider.
 * The provider callback is never invoked when any identity or ritual check fails.
 */
export async function dispatchTaskWithRitualGateUsingReader<T>(options: {
    reader: RitualGateReader;
    config: RitualTaskGateConfig;
    did: string;
    agentAddress: Address;
    dispatch: (eligibility: RitualEligibility) => Promise<T>;
}): Promise<T> {
    const eligibility = await assertRitualTaskEligibility(
        options.reader, options.config, options.did, options.agentAddress,
    );
    return options.dispatch(eligibility);
}

export interface RitualTaskProvider<TTask, TResult> {
    assignTask(input: { task: TTask; eligibility: RitualEligibility }): Promise<TResult>;
}

/**
 * A dispatch boundary that checks eligibility afresh on every assignment.
 * Keep the provider private to this instance; do not expose an unguarded
 * assignment route beside it.
 */
export class RitualGatedTaskDispatcher<TTask, TResult> {
    constructor(
        private readonly readerFactory: () => RitualGateReader | Promise<RitualGateReader>,
        private readonly config: RitualTaskGateConfig,
        private readonly provider: RitualTaskProvider<TTask, TResult>,
    ) {}

    async assign(input: {
        task: TTask;
        did: string;
        agentAddress: Address;
    }): Promise<TResult> {
        const reader = await this.readerFactory();
        return dispatchTaskWithRitualGateUsingReader({
            reader,
            config: this.config,
            did: input.did,
            agentAddress: input.agentAddress,
            dispatch: (eligibility) => this.provider.assignTask({
                task: input.task,
                eligibility,
            }),
        });
    }
}

/**
 * RPC-backed convenience wrapper. The provider callback runs only after
 * DID ownership and the RitualCoordinator admission gate pass.
 */
export function createRpcRitualGateReader(
    rpcUrl: string,
    config: RitualTaskGateConfig,
): RitualGateReader {
    if (!rpcUrl.startsWith("http://") && !rpcUrl.startsWith("https://")) {
        throw new Error("Ritual task gate: rpcUrl must be an HTTP(S) URL");
    }
    const client = publicClientFor({ rpcUrl, chainId: config.chainId });
    return {
        getChainId: () => client.getChainId(),
        getBlockNumber: () => client.getBlockNumber(),
        getCode: ({ address, blockNumber }) => client.getCode({ address, blockNumber }),
        getRegisteredAgent: (did, blockNumber) => client.readContract({
            address: config.didRegistry,
            abi: DID_REGISTRY_ABI,
            functionName: "agentOf",
            args: [did],
            blockNumber,
        }),
        canReceiveTasks: (did, blockNumber) => client.readContract({
            address: config.ritualCoordinator,
            abi: RITUAL_COORDINATOR_ABI,
            functionName: "canReceiveTasks",
            args: [did],
            blockNumber,
        }),
    };
}

/**
 * RPC-backed convenience wrapper. The provider callback runs only after
 * DID ownership and the RitualCoordinator admission gate pass.
 */
export async function dispatchTaskWithRitualGate<T>(options: {
    rpcUrl: string;
    config: RitualTaskGateConfig;
    did: string;
    agentAddress: Address;
    dispatch: (eligibility: RitualEligibility) => Promise<T>;
}): Promise<T> {
    const reader = createRpcRitualGateReader(options.rpcUrl, options.config);
    return dispatchTaskWithRitualGateUsingReader({
        reader,
        config: options.config,
        did: options.did,
        agentAddress: options.agentAddress,
        dispatch: options.dispatch,
    });
}

export interface MGPConnection {
    manifest: AionaraManifest;
    config: ResolvedMGPConfig;
    preflight: PreflightResult;
    register(opts: Omit<RegisterOpts, "config">): Promise<Hex>;
    donate(opts: Omit<DonateOpts, "config">): Promise<Hex>;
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
            verifySeal: () => verifySeal(config),
        };
    },
};

function hexToBytes32(value: string): Uint8Array {
    const hex = value.startsWith("did:mgp:") ? value.slice("did:mgp:".length) : value.startsWith("0x") ? value.slice(2) : value;
    if (!/^[0-9a-fA-F]{64}$/.test(hex)) throw new Error(`hexToBytes32: expected exactly 64 hexadecimal characters, got ${hex.length}`);
    const bytes = new Uint8Array(32);
    for (let i = 0; i < 32; i++) bytes[i] = Number.parseInt(hex.slice(i * 2, i * 2 + 2), 16);
    return bytes;
}

function bytesToHex(bytes: Uint8Array): string {
    return Array.from(bytes).map((value) => value.toString(16).padStart(2, "0")).join("");
}

function randomBytes32(): Hex {
    return `0x${randomBytes(32).toString("hex")}` as Hex;
}
