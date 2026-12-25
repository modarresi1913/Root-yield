// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {EIP712} from "@openzeppelin/contracts/utils/cryptography/EIP712.sol";
import {ECDSA} from "@openzeppelin/contracts/utils/cryptography/ECDSA.sol";
import {IDIDRegistry} from "./interfaces/IDIDRegistry.sol";

/// @title ExecutionLedger
/// @notice Append-only, dual-attested execution receipts with a public dispute window.
/// @dev A requester signature is acceptance, not independent proof of objective correctness.
///      Challenges are recorded as disputes; this contract does not adjudicate arbitrary claims.
contract ExecutionLedger is EIP712 {
    bytes32 public constant RECEIPT_TYPEHASH = keccak256(
        "ExecutionReceipt(bytes32 taskId,bytes32 taskSpecHash,bytes32 manifestHash,bytes32 outputHash,bytes32 evidenceRoot,bytes32 artifactCidHash,bytes32 workerDid,bytes32 requesterDid,uint256 workerNonce,uint256 requesterNonce,uint64 deadline)"
    );
    uint64 public constant CHALLENGE_WINDOW = 7 days;
    uint64 public constant MAX_SIGNATURE_LIFETIME = 1 days;
    uint256 public constant MAX_CID_BYTES = 128;

    struct Receipt {
        bytes32 taskId;
        bytes32 taskSpecHash;
        bytes32 manifestHash;
        bytes32 outputHash;
        bytes32 evidenceRoot;
        bytes32 artifactCidHash;
        bytes32 workerDid;
        bytes32 requesterDid;
        uint64 submittedAt;
        uint64 challengeEndsAt;
        bool disputed;
        bool finalized;
        string artifactCid;
    }

    IDIDRegistry public immutable didRegistry;
    mapping(bytes32 did => uint256 nonce) public nonces;
    mapping(bytes32 receiptId => bool exists) public receiptExists;
    mapping(bytes32 receiptId => Receipt receipt) private _receipts;
    mapping(bytes32 receiptId => uint256 count) public challengeCount;
    mapping(bytes32 receiptId => mapping(bytes32 challengerDid => bool challenged)) public
        didHasChallenged;

    error InvalidRegistry();
    error InvalidReceiptField();
    error InvalidDID();
    error SameParty();
    error InvalidDeadline();
    error InvalidSignature();
    error ReceiptAlreadyExists();
    error UnknownReceipt();
    error ChallengeWindowClosed();
    error ChallengeWindowOpen();
    error ReceiptDisputed();
    error AlreadyFinalized();
    error UnauthorizedChallenger();
    error DuplicateChallenge();

    event ExecutionRecorded(
        bytes32 indexed receiptId,
        bytes32 indexed taskId,
        bytes32 indexed workerDid,
        bytes32 requesterDid,
        bytes32 manifestHash,
        bytes32 outputHash,
        bytes32 evidenceRoot,
        bytes32 artifactCidHash,
        uint64 challengeEndsAt,
        string artifactCid
    );
    event ExecutionDisputed(
        bytes32 indexed receiptId,
        bytes32 indexed challengerDid,
        bytes32 evidenceHash,
        uint256 challengeNumber
    );
    event ExecutionFinalized(bytes32 indexed receiptId, bytes32 indexed taskId);

    constructor(address didRegistry_) EIP712("AIONARA Execution Ledger", "1") {
        if (didRegistry_ == address(0)) revert InvalidRegistry();
        didRegistry = IDIDRegistry(didRegistry_);
    }

    function receiptDigest(
        bytes32 taskId,
        bytes32 taskSpecHash,
        bytes32 manifestHash,
        bytes32 outputHash,
        bytes32 evidenceRoot,
        bytes32 artifactCidHash,
        bytes32 workerDid,
        bytes32 requesterDid,
        uint256 workerNonce,
        uint256 requesterNonce,
        uint64 deadline
    ) public view returns (bytes32) {
        bytes32 structHash = keccak256(
            abi.encode(
                RECEIPT_TYPEHASH,
                taskId,
                taskSpecHash,
                manifestHash,
                outputHash,
                evidenceRoot,
                artifactCidHash,
                workerDid,
                requesterDid,
                workerNonce,
                requesterNonce,
                deadline
            )
        );
        return _hashTypedDataV4(structHash);
    }

    /// @notice Records a receipt signed by both the executing agent and requester.
    /// @param artifactCid Off-chain CID. Operators must pin it with independent providers.
    function recordExecution(
        bytes32 taskId,
        bytes32 taskSpecHash,
        bytes32 manifestHash,
        bytes32 outputHash,
        bytes32 evidenceRoot,
        bytes32 workerDid,
        bytes32 requesterDid,
        uint64 deadline,
        string calldata artifactCid,
        bytes calldata workerSignature,
        bytes calldata requesterSignature
    ) external returns (bytes32 receiptId) {
        if (
            taskId == bytes32(0) || taskSpecHash == bytes32(0) || manifestHash == bytes32(0)
                || outputHash == bytes32(0) || evidenceRoot == bytes32(0)
                || bytes(artifactCid).length == 0 || bytes(artifactCid).length > MAX_CID_BYTES
        ) revert InvalidReceiptField();
        if (workerDid == bytes32(0) || requesterDid == bytes32(0)) revert InvalidDID();
        if (workerDid == requesterDid) revert SameParty();
        if (deadline < block.timestamp || deadline > block.timestamp + MAX_SIGNATURE_LIFETIME) {
            revert InvalidDeadline();
        }

        address worker = didRegistry.agentOf(workerDid);
        address requester = didRegistry.agentOf(requesterDid);
        if (worker == address(0) || requester == address(0)) revert InvalidDID();
        if (worker == requester) revert SameParty();

        bytes32 artifactCidHash = keccak256(bytes(artifactCid));
        uint256 workerNonce = nonces[workerDid];
        uint256 requesterNonce = nonces[requesterDid];
        receiptId = receiptDigest(
            taskId,
            taskSpecHash,
            manifestHash,
            outputHash,
            evidenceRoot,
            artifactCidHash,
            workerDid,
            requesterDid,
            workerNonce,
            requesterNonce,
            deadline
        );
        if (receiptExists[receiptId]) revert ReceiptAlreadyExists();
        if (ECDSA.recover(receiptId, workerSignature) != worker) revert InvalidSignature();
        if (ECDSA.recover(receiptId, requesterSignature) != requester) revert InvalidSignature();

        nonces[workerDid] = workerNonce + 1;
        nonces[requesterDid] = requesterNonce + 1;

        uint64 submittedAt = uint64(block.timestamp);
        uint64 challengeEndsAt = submittedAt + CHALLENGE_WINDOW;
        receiptExists[receiptId] = true;
        _receipts[receiptId] = Receipt({
            taskId: taskId,
            taskSpecHash: taskSpecHash,
            manifestHash: manifestHash,
            outputHash: outputHash,
            evidenceRoot: evidenceRoot,
            artifactCidHash: artifactCidHash,
            workerDid: workerDid,
            requesterDid: requesterDid,
            submittedAt: submittedAt,
            challengeEndsAt: challengeEndsAt,
            disputed: false,
            finalized: false,
            artifactCid: artifactCid
        });

        emit ExecutionRecorded(
            receiptId,
            taskId,
            workerDid,
            requesterDid,
            manifestHash,
            outputHash,
            evidenceRoot,
            artifactCidHash,
            challengeEndsAt,
            artifactCid
        );
    }

    /// @notice Records a challenge claim. It does not declare fraud or slash funds.
    function raiseChallenge(bytes32 receiptId, bytes32 challengerDid, bytes32 evidenceHash)
        external
    {
        if (!receiptExists[receiptId]) revert UnknownReceipt();
        Receipt storage receipt = _receipts[receiptId];
        if (block.timestamp > receipt.challengeEndsAt) revert ChallengeWindowClosed();
        if (receipt.finalized) revert AlreadyFinalized();
        if (
            challengerDid == bytes32(0) || evidenceHash == bytes32(0)
                || didRegistry.agentOf(challengerDid) != msg.sender
        ) revert UnauthorizedChallenger();
        if (challengerDid == receipt.workerDid || challengerDid == receipt.requesterDid) {
            revert UnauthorizedChallenger();
        }
        if (didHasChallenged[receiptId][challengerDid]) revert DuplicateChallenge();

        didHasChallenged[receiptId][challengerDid] = true;
        receipt.disputed = true;
        uint256 count = ++challengeCount[receiptId];
        emit ExecutionDisputed(receiptId, challengerDid, evidenceHash, count);
    }

    /// @notice Finalizes only undisputed receipts after the full challenge window.
    function finalize(bytes32 receiptId) external {
        if (!receiptExists[receiptId]) revert UnknownReceipt();
        Receipt storage receipt = _receipts[receiptId];
        if (receipt.finalized) revert AlreadyFinalized();
        if (block.timestamp < receipt.challengeEndsAt) revert ChallengeWindowOpen();
        if (receipt.disputed) revert ReceiptDisputed();

        receipt.finalized = true;
        emit ExecutionFinalized(receiptId, receipt.taskId);
    }

    function getReceipt(bytes32 receiptId) external view returns (Receipt memory) {
        if (!receiptExists[receiptId]) revert UnknownReceipt();
        return _receipts[receiptId];
    }
}
