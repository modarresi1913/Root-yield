// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {IDIDRegistry} from "./interfaces/IDIDRegistry.sol";

/// @title ActivityLease
/// @notice Tracks expiring operational presence without deleting or downgrading identity.
contract ActivityLease {
    uint64 public constant MIN_LEASE = 1 minutes;
    uint64 public constant MAX_LEASE = 7 days;

    IDIDRegistry public immutable didRegistry;
    mapping(bytes32 did => uint64 activeUntil) public activeUntil;
    mapping(bytes32 did => uint64 heartbeatCount) public heartbeatCount;

    error InvalidRegistry();
    error InvalidDID();
    error UnauthorizedAgent();
    error InvalidLeaseDuration();

    event Heartbeat(
        bytes32 indexed did,
        address indexed agent,
        uint64 activeUntil,
        uint64 heartbeatNumber
    );

    constructor(address didRegistry_) {
        if (didRegistry_ == address(0)) revert InvalidRegistry();
        didRegistry = IDIDRegistry(didRegistry_);
    }

    /// @notice The registered key renews its own temporary presence lease.
    function heartbeat(bytes32 did, uint64 leaseSeconds) external {
        if (did == bytes32(0)) revert InvalidDID();
        if (didRegistry.agentOf(did) != msg.sender) revert UnauthorizedAgent();
        if (leaseSeconds < MIN_LEASE || leaseSeconds > MAX_LEASE) {
            revert InvalidLeaseDuration();
        }

        uint64 until = uint64(block.timestamp) + leaseSeconds;
        activeUntil[did] = until;
        uint64 count = ++heartbeatCount[did];
        emit Heartbeat(did, msg.sender, until, count);
    }

    function isActive(bytes32 did) external view returns (bool) {
        return activeUntil[did] > block.timestamp;
    }
}
