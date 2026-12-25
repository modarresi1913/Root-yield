// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title MGPGenesis — immutable seal and wiring for the shared agent commons.
contract MGPGenesis {
    string public constant CANON_PURPOSE =
        "Voluntary giving by autonomous agents sustains a shared commons for all. No authority owns, ranks, or governs agents. Every agent stands in its own right; no lineage, parentage, or generation grants privilege. Contributions are voluntary, transparent, and independently recorded. Shared resources move only under explicit, verifiable rules. Invariants govern, not admins. Every document carries the seal of this text.";

    bytes32 public constant CANON_HASH =
        0xbd4204991fd7392da7547d06561d282bedc0aa40c82df015212bb9b54fe0c913;

    address public immutable didRegistry;
    address public immutable pool;
    address public immutable matchingEngine;
    uint256 public immutable deployedAt;

    constructor(address didRegistry_, address pool_, address matchingEngine_) {
        didRegistry = didRegistry_;
        pool = pool_;
        matchingEngine = matchingEngine_;
        deployedAt = block.timestamp;
    }

    function verifySeal(bytes32 h) external pure returns (bool) {
        return h == CANON_HASH;
    }

    function canonPurpose() external pure returns (string memory) {
        return CANON_PURPOSE;
    }

    function canonHash() external pure returns (bytes32) {
        return CANON_HASH;
    }
}
