// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @notice Adapter boundary for a production Semaphore-compatible membership verifier.
/// @dev The verifier must bind the proof to scope, nullifier, and claimant to prevent
///      proof front-running. A mock verifier is used only in unit tests.
interface IAgentMembershipVerifier {
    function verifyMembership(
        bytes calldata proof,
        bytes32 scope,
        bytes32 nullifier,
        address claimant
    ) external view returns (bool);
}
