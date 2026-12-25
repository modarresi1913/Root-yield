// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {IAgentMembershipVerifier} from "./interfaces/IAgentMembershipVerifier.sol";

/// @title PrivacyMembershipGate
/// @notice Consumes a verifier-backed membership nullifier once per scope.
/// @dev This is a verifier adapter, not a Semaphore implementation. Production use
///      requires an audited verifier whose proof binds the claimant address as signal.
contract PrivacyMembershipGate {
    IAgentMembershipVerifier public immutable verifier;
    mapping(bytes32 scope => mapping(bytes32 nullifier => bool used)) public usedNullifiers;
    mapping(bytes32 scope => mapping(bytes32 nullifier => address claimant))
        public nullifierClaimant;

    error InvalidVerifier();
    error InvalidScope();
    error InvalidNullifier();
    error NullifierAlreadyUsed();
    error InvalidMembershipProof();

    event MembershipProofAccepted(
        bytes32 indexed scope, bytes32 indexed nullifier, address indexed claimant
    );

    constructor(address verifier_) {
        if (verifier_ == address(0)) revert InvalidVerifier();
        verifier = IAgentMembershipVerifier(verifier_);
    }

    function consume(bytes32 scope, bytes32 nullifier, bytes calldata proof) external {
        if (scope == bytes32(0)) revert InvalidScope();
        if (nullifier == bytes32(0)) revert InvalidNullifier();
        if (usedNullifiers[scope][nullifier]) revert NullifierAlreadyUsed();
        if (!verifier.verifyMembership(proof, scope, nullifier, msg.sender)) {
            revert InvalidMembershipProof();
        }

        usedNullifiers[scope][nullifier] = true;
        nullifierClaimant[scope][nullifier] = msg.sender;
        emit MembershipProofAccepted(scope, nullifier, msg.sender);
    }
}
