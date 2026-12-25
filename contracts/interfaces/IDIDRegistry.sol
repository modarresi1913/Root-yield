// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface IDIDRegistry {
    function isRegistered(bytes32 did) external view returns (bool);
    function agentOf(bytes32 did) external view returns (address);
    function didOf(address agent) external view returns (bytes32);
    function registeredAtOf(bytes32 did) external view returns (uint64);
}
