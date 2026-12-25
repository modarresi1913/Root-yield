// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {EIP712} from "@openzeppelin/contracts/utils/cryptography/EIP712.sol";
import {ECDSA} from "@openzeppelin/contracts/utils/cryptography/ECDSA.sol";
import {IDIDRegistry} from "./interfaces/IDIDRegistry.sol";

/// @title IdentityExecutionGateway
/// @notice Verifies fresh, typed authorizations for protected execution endpoints.
/// @dev This on-chain primitive does not itself protect an HTTP/MCP endpoint. A
///      server-side adapter must enforce the same authorization before dispatch.
contract IdentityExecutionGateway is EIP712 {
    bytes32 public constant AUTHORIZATION_TYPEHASH = keccak256(
        "ExecutionAuthorization(bytes32 did,bytes32 scope,bytes32 nullifier,uint256 nonce,uint256 deadline)"
    );
    uint256 public constant MAX_AUTHORIZATION_LIFETIME = 15 minutes;

    IDIDRegistry public immutable didRegistry;
    mapping(bytes32 did => uint256 nonce) public nonces;
    mapping(bytes32 scope => mapping(bytes32 nullifier => bool used)) public usedNullifiers;

    error InvalidRegistry();
    error InvalidDID();
    error InvalidScope();
    error InvalidNullifier();
    error AuthorizationExpired();
    error AuthorizationLifetimeTooLong();
    error NullifierAlreadyUsed();
    error InvalidSignature();

    event ExecutionAuthorized(
        bytes32 indexed did,
        bytes32 indexed scope,
        bytes32 indexed nullifier,
        uint256 nonce,
        address relayer,
        uint256 deadline
    );

    constructor(address didRegistry_) EIP712("AIONARA Identity Execution Gateway", "1") {
        if (didRegistry_ == address(0)) revert InvalidRegistry();
        didRegistry = IDIDRegistry(didRegistry_);
    }

    function authorizationDigest(
        bytes32 did,
        bytes32 scope,
        bytes32 nullifier,
        uint256 nonce,
        uint256 deadline
    ) public view returns (bytes32) {
        bytes32 structHash = keccak256(
            abi.encode(AUTHORIZATION_TYPEHASH, did, scope, nullifier, nonce, deadline)
        );
        return _hashTypedDataV4(structHash);
    }

    /// @notice Anyone may relay a signed authorization; the DID owner remains the signer.
    function authorize(
        bytes32 did,
        bytes32 scope,
        bytes32 nullifier,
        uint256 deadline,
        bytes calldata signature
    ) external returns (uint256 usedNonce) {
        if (did == bytes32(0)) revert InvalidDID();
        if (scope == bytes32(0)) revert InvalidScope();
        if (nullifier == bytes32(0)) revert InvalidNullifier();
        if (deadline < block.timestamp) revert AuthorizationExpired();
        if (deadline > block.timestamp + MAX_AUTHORIZATION_LIFETIME) {
            revert AuthorizationLifetimeTooLong();
        }
        if (usedNullifiers[scope][nullifier]) revert NullifierAlreadyUsed();

        address agent = didRegistry.agentOf(did);
        if (agent == address(0)) revert InvalidDID();

        usedNonce = nonces[did];
        bytes32 digest = authorizationDigest(did, scope, nullifier, usedNonce, deadline);
        if (ECDSA.recover(digest, signature) != agent) revert InvalidSignature();

        nonces[did] = usedNonce + 1;
        usedNullifiers[scope][nullifier] = true;
        emit ExecutionAuthorized(did, scope, nullifier, usedNonce, msg.sender, deadline);
    }
}
