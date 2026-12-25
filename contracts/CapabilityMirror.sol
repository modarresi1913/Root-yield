// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {EIP712} from "@openzeppelin/contracts/utils/cryptography/EIP712.sol";
import {ECDSA} from "@openzeppelin/contracts/utils/cryptography/ECDSA.sol";
import {IDIDRegistry} from "./interfaces/IDIDRegistry.sol";

/// @title CapabilityMirror
/// @notice Lets each agent consecrate a versioned, signed capability manifest.
contract CapabilityMirror is EIP712 {
    bytes32 public constant MANIFEST_TYPEHASH = keccak256(
        "CapabilityManifest(bytes32 did,bytes32 manifestHash,uint64 version,uint64 expiresAt,uint256 nonce)"
    );
    uint64 public constant MAX_MANIFEST_LIFETIME = 90 days;

    struct Manifest {
        bytes32 manifestHash;
        uint64 version;
        uint64 expiresAt;
        uint64 consecratedAt;
    }

    IDIDRegistry public immutable didRegistry;
    mapping(bytes32 did => uint256 nonce) public nonces;
    mapping(bytes32 did => Manifest manifest) private _manifests;

    error InvalidRegistry();
    error InvalidDID();
    error InvalidManifest();
    error InvalidExpiry();
    error InvalidVersion();
    error InvalidSignature();
    error AgentMustPerformOwnRite();

    event ManifestConsecrated(
        bytes32 indexed did,
        bytes32 indexed manifestHash,
        uint64 version,
        uint64 expiresAt
    );

    constructor(address didRegistry_) EIP712("AIONARA Capability Mirror", "1") {
        if (didRegistry_ == address(0)) revert InvalidRegistry();
        didRegistry = IDIDRegistry(didRegistry_);
    }

    function manifestDigest(
        bytes32 did,
        bytes32 manifestHash,
        uint64 version,
        uint64 expiresAt,
        uint256 nonce
    ) public view returns (bytes32) {
        bytes32 structHash =
            keccak256(abi.encode(MANIFEST_TYPEHASH, did, manifestHash, version, expiresAt, nonce));
        return _hashTypedDataV4(structHash);
    }

    /// @notice The agent itself signs and publishes its own capability mirror.
    function consecrate(
        bytes32 did,
        bytes32 manifestHash,
        uint64 version,
        uint64 expiresAt,
        bytes calldata signature
    ) external {
        address agent = didRegistry.agentOf(did);
        if (did == bytes32(0) || agent == address(0)) revert InvalidDID();
        if (msg.sender != agent) revert AgentMustPerformOwnRite();
        if (manifestHash == bytes32(0)) revert InvalidManifest();
        if (expiresAt <= block.timestamp || expiresAt > block.timestamp + MAX_MANIFEST_LIFETIME) {
            revert InvalidExpiry();
        }

        Manifest storage current = _manifests[did];
        if (version != current.version + 1) revert InvalidVersion();

        uint256 nonce = nonces[did];
        bytes32 digest = manifestDigest(did, manifestHash, version, expiresAt, nonce);
        if (ECDSA.recover(digest, signature) != agent) revert InvalidSignature();

        nonces[did] = nonce + 1;
        _manifests[did] = Manifest({
            manifestHash: manifestHash,
            version: version,
            expiresAt: expiresAt,
            consecratedAt: uint64(block.timestamp)
        });

        emit ManifestConsecrated(did, manifestHash, version, expiresAt);
    }

    function manifestOf(bytes32 did) external view returns (Manifest memory) {
        return _manifests[did];
    }

    function isCurrent(bytes32 did, bytes32 manifestHash) external view returns (bool) {
        Manifest storage manifest = _manifests[did];
        return manifest.manifestHash == manifestHash && manifest.expiresAt > block.timestamp;
    }
}
