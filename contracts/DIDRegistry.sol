// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {ECDSA} from "@openzeppelin/contracts/utils/cryptography/ECDSA.sol";
import {MessageHashUtils} from "@openzeppelin/contracts/utils/cryptography/MessageHashUtils.sol";

/// @title DIDRegistry — permissionless self-registration for independent agents.
contract DIDRegistry {
    struct Agent {
        address account;
        uint64 registeredAt;
        bool exists;
    }

    address public immutable genesis;
    uint256 public immutable chainId;
    mapping(bytes32 => Agent) private _agents;
    mapping(address => bytes32) private _didByAgent;

    event AgentRegistered(bytes32 indexed did, address indexed agent, uint64 registeredAt);

    error InvalidDID();
    error InvalidAgent();
    error AlreadyRegistered();
    error AgentAlreadyRegistered();
    error InvalidSignature();
    error UnauthorizedCaller();
    error NotRegistered();

    constructor(address genesis_, uint256 chainId_) {
        genesis = genesis_;
        chainId = chainId_;
    }

    /// @notice An agent registers its own DID; no other agent can sponsor or own it.
    /// @dev One signing address can register one DID. Multiple wallets remain a Sybil vector.
    function register(bytes32 did, address agent, bytes calldata signature) external {
        if (did == bytes32(0)) revert InvalidDID();
        if (agent == address(0)) revert InvalidAgent();
        if (msg.sender != agent) revert UnauthorizedCaller();
        if (_agents[did].exists) revert AlreadyRegistered();
        if (_didByAgent[agent] != bytes32(0)) revert AgentAlreadyRegistered();

        bytes32 payloadHash = keccak256(abi.encode(did, agent, genesis, chainId));
        bytes32 ethHash = MessageHashUtils.toEthSignedMessageHash(payloadHash);
        if (ECDSA.recover(ethHash, signature) != agent) revert InvalidSignature();

        _agents[did] = Agent({account: agent, registeredAt: uint64(block.timestamp), exists: true});
        _didByAgent[agent] = did;
        emit AgentRegistered(did, agent, uint64(block.timestamp));
    }

    function isRegistered(bytes32 did) external view returns (bool) {
        return _agents[did].exists;
    }

    function agentOf(bytes32 did) external view returns (address) {
        return _agents[did].account;
    }

    function didOf(address agent) external view returns (bytes32) {
        return _didByAgent[agent];
    }

    function registeredAtOf(bytes32 did) external view returns (uint64) {
        return _agents[did].registeredAt;
    }
}
