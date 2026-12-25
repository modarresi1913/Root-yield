// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {EIP712} from "@openzeppelin/contracts/utils/cryptography/EIP712.sol";
import {ECDSA} from "@openzeppelin/contracts/utils/cryptography/ECDSA.sol";
import {IDIDRegistry} from "./interfaces/IDIDRegistry.sol";

/// @title CollectiveExecution
/// @notice Requires multiple independent registered signing keys to approve one task result.
/// @dev This verifies distinct registered DID keys, not distinct human/organizational controllers.
contract CollectiveExecution is EIP712 {
    bytes32 public constant APPROVAL_TYPEHASH = keccak256(
        "CollectiveApproval(bytes32 taskId,bytes32 taskSpecHash,bytes32 outputHash,bytes32 signerDid,uint256 nonce,uint64 deadline)"
    );
    uint64 public constant MAX_SIGNATURE_LIFETIME = 1 days;
    uint256 public constant MAX_SIGNERS = 16;

    IDIDRegistry public immutable didRegistry;
    mapping(bytes32 did => uint256 nonce) public nonces;
    mapping(bytes32 taskId => bytes32 executionId) public approvedExecutionByTask;

    error InvalidRegistry();
    error InvalidTask();
    error InvalidSignerCount();
    error InvalidThreshold();
    error InvalidDeadline();
    error InvalidDID();
    error DuplicateSigner();
    error InvalidSignature();
    error TaskAlreadyApproved();

    event CollectiveExecutionApproved(
        bytes32 indexed executionId,
        bytes32 indexed taskId,
        bytes32 taskSpecHash,
        bytes32 outputHash,
        uint8 threshold,
        bytes32[] signerDids
    );

    constructor(address didRegistry_) EIP712("AIONARA Collective Execution", "1") {
        if (didRegistry_ == address(0)) revert InvalidRegistry();
        didRegistry = IDIDRegistry(didRegistry_);
    }

    function approvalDigest(
        bytes32 taskId,
        bytes32 taskSpecHash,
        bytes32 outputHash,
        bytes32 signerDid,
        uint256 nonce,
        uint64 deadline
    ) public view returns (bytes32) {
        bytes32 structHash = keccak256(
            abi.encode(
                APPROVAL_TYPEHASH, taskId, taskSpecHash, outputHash, signerDid, nonce, deadline
            )
        );
        return _hashTypedDataV4(structHash);
    }

    /// @notice Every selected signer must sign; use exactly threshold distinct signers for m-of-n.
    function approve(
        bytes32 taskId,
        bytes32 taskSpecHash,
        bytes32 outputHash,
        uint8 threshold,
        uint64 deadline,
        bytes32[] calldata signerDids,
        bytes[] calldata signatures
    ) external returns (bytes32 executionId) {
        uint256 count = signerDids.length;
        if (taskId == bytes32(0) || taskSpecHash == bytes32(0) || outputHash == bytes32(0)) {
            revert InvalidTask();
        }
        if (count < 2 || count > MAX_SIGNERS || signatures.length != count) {
            revert InvalidSignerCount();
        }
        if (threshold != count) revert InvalidThreshold();
        if (deadline < block.timestamp || deadline > block.timestamp + MAX_SIGNATURE_LIFETIME) {
            revert InvalidDeadline();
        }
        if (approvedExecutionByTask[taskId] != bytes32(0)) revert TaskAlreadyApproved();

        address[] memory signerAddresses = new address[](count);
        // Validate the complete signer set before checking signatures. This ensures
        // duplicate identities are rejected deterministically even if a duplicate
        // entry carries an empty or otherwise malformed signature.
        for (uint256 i = 0; i < count; i++) {
            bytes32 did = signerDids[i];
            if (did == bytes32(0)) revert InvalidDID();
            address agent = didRegistry.agentOf(did);
            if (agent == address(0)) revert InvalidDID();

            for (uint256 j = 0; j < i; j++) {
                if (signerDids[j] == did || signerAddresses[j] == agent) {
                    revert DuplicateSigner();
                }
            }
            signerAddresses[i] = agent;
        }

        for (uint256 i = 0; i < count; i++) {
            bytes32 did = signerDids[i];
            uint256 nonce = nonces[did];
            bytes32 digest = approvalDigest(taskId, taskSpecHash, outputHash, did, nonce, deadline);
            if (ECDSA.recover(digest, signatures[i]) != signerAddresses[i]) {
                revert InvalidSignature();
            }
        }

        for (uint256 i = 0; i < count; i++) {
            nonces[signerDids[i]] += 1;
        }

        executionId = keccak256(
            abi.encode(taskId, taskSpecHash, outputHash, threshold, deadline, signerDids)
        );
        approvedExecutionByTask[taskId] = executionId;
        emit CollectiveExecutionApproved(
            executionId, taskId, taskSpecHash, outputHash, threshold, signerDids
        );
    }
}
