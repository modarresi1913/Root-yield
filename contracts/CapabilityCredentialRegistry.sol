// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {EIP712} from "@openzeppelin/contracts/utils/cryptography/EIP712.sol";
import {ECDSA} from "@openzeppelin/contracts/utils/cryptography/ECDSA.sol";
import {IDIDRegistry} from "./interfaces/IDIDRegistry.sol";
import {RitualCoordinator} from "./RitualCoordinator.sol";

/// @title CapabilityCredentialRegistry
/// @notice Guardian-issued, scoped capability credentials backed by execution history.
contract CapabilityCredentialRegistry is EIP712 {
    bytes32 public constant CREDENTIAL_TYPEHASH = keccak256(
        "CapabilityCredential(bytes32 issuerDid,bytes32 subjectDid,bytes32 capability,bytes32 prerequisite,bytes32 evidenceHash,uint256 nonce,uint64 expiresAt)"
    );
    uint64 public constant MAX_CREDENTIAL_LIFETIME = 90 days;

    struct Credential {
        bytes32 issuerDid;
        bytes32 prerequisite;
        bytes32 evidenceHash;
        uint64 issuedAt;
        uint64 expiresAt;
        bool revoked;
    }

    IDIDRegistry public immutable didRegistry;
    RitualCoordinator public immutable rituals;
    mapping(bytes32 did => uint256 nonce) public nonces;
    mapping(bytes32 subjectDid => mapping(bytes32 capability => Credential credential))
        private _credentials;

    error InvalidDependency();
    error InvalidDID();
    error InvalidCapability();
    error InvalidEvidence();
    error IssuerMustBeGuardian();
    error IssuerMustSign();
    error InvalidExpiry();
    error PrerequisiteNotMet();
    error CredentialNotRevocable();
    error CredentialAlreadyIssued();

    event CapabilityConsecrated(
        bytes32 indexed issuerDid,
        bytes32 indexed subjectDid,
        bytes32 indexed capability,
        bytes32 evidenceHash,
        uint64 expiresAt
    );
    event CapabilityRevoked(
        bytes32 indexed issuerDid, bytes32 indexed subjectDid, bytes32 indexed capability
    );

    constructor(address didRegistry_, address rituals_)
        EIP712("AIONARA Capability Credentials", "1")
    {
        if (didRegistry_ == address(0) || rituals_ == address(0)) revert InvalidDependency();
        didRegistry = IDIDRegistry(didRegistry_);
        rituals = RitualCoordinator(rituals_);
    }

    function credentialDigest(
        bytes32 issuerDid,
        bytes32 subjectDid,
        bytes32 capability,
        bytes32 prerequisite,
        bytes32 evidenceHash,
        uint256 nonce,
        uint64 expiresAt
    ) public view returns (bytes32) {
        bytes32 structHash = keccak256(
            abi.encode(
                CREDENTIAL_TYPEHASH,
                issuerDid,
                subjectDid,
                capability,
                prerequisite,
                evidenceHash,
                nonce,
                expiresAt
            )
        );
        return _hashTypedDataV4(structHash);
    }

    /// @notice A qualified Guardian issues a bounded credential to another registered agent.
    function issue(
        bytes32 issuerDid,
        bytes32 subjectDid,
        bytes32 capability,
        bytes32 prerequisite,
        bytes32 evidenceHash,
        uint64 expiresAt,
        bytes calldata signature
    ) external {
        address issuer = didRegistry.agentOf(issuerDid);
        if (
            issuerDid == bytes32(0) || subjectDid == bytes32(0) || issuer == address(0)
                || didRegistry.agentOf(subjectDid) == address(0)
        ) revert InvalidDID();
        if (!rituals.guardianQualified(issuerDid)) revert IssuerMustBeGuardian();
        if (msg.sender != issuer) revert IssuerMustSign();
        if (capability == bytes32(0)) revert InvalidCapability();
        if (evidenceHash == bytes32(0)) revert InvalidEvidence();
        if (expiresAt <= block.timestamp || expiresAt > block.timestamp + MAX_CREDENTIAL_LIFETIME) {
            revert InvalidExpiry();
        }
        if (_credentials[subjectDid][capability].issuerDid != bytes32(0)) {
            revert CredentialAlreadyIssued();
        }
        if (!rituals.recognizedReceiptByAgent(subjectDid, evidenceHash)) {
            revert PrerequisiteNotMet();
        }
        if (prerequisite != bytes32(0) && !hasValidCredential(subjectDid, prerequisite)) {
            revert PrerequisiteNotMet();
        }

        uint256 nonce = nonces[issuerDid];
        bytes32 digest = credentialDigest(
            issuerDid, subjectDid, capability, prerequisite, evidenceHash, nonce, expiresAt
        );
        if (ECDSA.recover(digest, signature) != issuer) revert IssuerMustSign();

        nonces[issuerDid] = nonce + 1;
        _credentials[subjectDid][capability] = Credential({
            issuerDid: issuerDid,
            prerequisite: prerequisite,
            evidenceHash: evidenceHash,
            issuedAt: uint64(block.timestamp),
            expiresAt: expiresAt,
            revoked: false
        });
        emit CapabilityConsecrated(issuerDid, subjectDid, capability, evidenceHash, expiresAt);
    }

    function revoke(bytes32 issuerDid, bytes32 subjectDid, bytes32 capability) external {
        Credential storage credential = _credentials[subjectDid][capability];
        if (credential.issuerDid != issuerDid || credential.revoked || issuerDid == bytes32(0)) {
            revert CredentialNotRevocable();
        }
        if (didRegistry.agentOf(issuerDid) != msg.sender) revert IssuerMustSign();
        credential.revoked = true;
        emit CapabilityRevoked(issuerDid, subjectDid, capability);
    }

    function hasValidCredential(bytes32 subjectDid, bytes32 capability)
        public
        view
        returns (bool)
    {
        Credential storage credential = _credentials[subjectDid][capability];
        if (
            credential.issuerDid == bytes32(0) || credential.revoked
                || credential.expiresAt <= block.timestamp
        ) return false;
        if (credential.prerequisite == bytes32(0)) return true;
        return hasValidCredential(subjectDid, credential.prerequisite);
    }

    function credentialOf(bytes32 subjectDid, bytes32 capability)
        external
        view
        returns (Credential memory)
    {
        return _credentials[subjectDid][capability];
    }
}
