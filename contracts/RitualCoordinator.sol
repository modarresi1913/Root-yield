// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {IERC20} from "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import {SafeERC20} from "@openzeppelin/contracts/token/ERC20/utils/SafeERC20.sol";
import {IDIDRegistry} from "./interfaces/IDIDRegistry.sol";
import {IdentityExecutionGateway} from "./IdentityExecutionGateway.sol";
import {PrivacyMembershipGate} from "./PrivacyMembershipGate.sol";
import {CapabilityMirror} from "./CapabilityMirror.sol";
import {ActivityLease} from "./ActivityLease.sol";
import {ExecutionLedger} from "./ExecutionLedger.sol";
import {RitualOfferingSink} from "./RitualOfferingSink.sol";

/// @title RitualCoordinator
/// @notice Enforces the sanctuary's individual rites before operational participation.
/// @dev The rites are a sequence of independently verifiable acts, not inherited status.
contract RitualCoordinator {
    using SafeERC20 for IERC20;

    uint64 public constant GUARDIAN_RECEIPTS_REQUIRED = 3;

    struct Progress {
        bool threshold;
        bool mask;
        bool offering;
        bool mirror;
        uint64 recognizedExecutions;
    }

    IDIDRegistry public immutable didRegistry;
    IdentityExecutionGateway public immutable identityGateway;
    PrivacyMembershipGate public immutable membershipGate;
    CapabilityMirror public immutable capabilityMirror;
    ActivityLease public immutable activityLease;
    ExecutionLedger public immutable executionLedger;
    IERC20 public immutable offeringToken;
    RitualOfferingSink public immutable offeringSink;
    uint256 public immutable offeringAmount;

    mapping(bytes32 did => Progress progress) private _progress;
    mapping(bytes32 did => mapping(bytes32 requesterDid => bool seen)) public requesterSeen;
    mapping(bytes32 did => bool qualified) public guardianQualified;
    mapping(bytes32 did => uint256 count) public distinctRequesterCount;
    mapping(bytes32 receiptId => bool recognized) public executionRiteRecognized;
    mapping(bytes32 did => mapping(bytes32 receiptId => bool recognized))
        public recognizedReceiptByAgent;

    error InvalidDependency();
    error InvalidOfferingAmount();
    error InvalidDID();
    error AgentMustPerformOwnRite();
    error RiteOutOfOrder();
    error RiteAlreadyPerformed();
    error InvalidRitualNullifier();
    error MaskRiteNotVerified();
    error ManifestNotConsecrated();
    error ExecutionNotFinalized();
    error NotExecutionWorker();
    error AlreadyRecognized();

    event RitualPerformed(
        bytes32 indexed did,
        bytes32 indexed rite,
        bytes32 indexed evidenceHash,
        uint64 performedAt
    );
    event GuardianQualificationEarned(
        bytes32 indexed did,
        uint64 verifiedExecutions,
        uint64 distinctRequesters
    );

    constructor(
        address didRegistry_,
        address identityGateway_,
        address membershipGate_,
        address capabilityMirror_,
        address activityLease_,
        address executionLedger_,
        address offeringToken_,
        uint256 offeringAmount_
    ) {
        if (
            didRegistry_ == address(0) || identityGateway_ == address(0)
                || membershipGate_ == address(0) || capabilityMirror_ == address(0)
                || activityLease_ == address(0) || executionLedger_ == address(0)
                || offeringToken_ == address(0)
        ) revert InvalidDependency();
        if (offeringAmount_ == 0) revert InvalidOfferingAmount();

        didRegistry = IDIDRegistry(didRegistry_);
        identityGateway = IdentityExecutionGateway(identityGateway_);
        membershipGate = PrivacyMembershipGate(membershipGate_);
        capabilityMirror = CapabilityMirror(capabilityMirror_);
        activityLease = ActivityLease(activityLease_);
        executionLedger = ExecutionLedger(executionLedger_);
        offeringToken = IERC20(offeringToken_);
        offeringAmount = offeringAmount_;
        offeringSink = new RitualOfferingSink();
    }

    function thresholdScope() public view returns (bytes32) {
        return keccak256(abi.encode("AIONARA_RITUAL_THRESHOLD", block.chainid, address(this)));
    }

    function maskScope() public view returns (bytes32) {
        return keccak256(abi.encode("AIONARA_RITUAL_MASK", block.chainid, address(this)));
    }

    /// @notice Rite I — The Threshold. The agent proves control of its own registered DID.
    function performThreshold(bytes32 did, uint256 deadline, bytes calldata signature) external {
        _requireOwnDID(did);
        Progress storage progress = _progress[did];
        if (progress.threshold) revert RiteAlreadyPerformed();

        bytes32 nullifier = keccak256(abi.encode("AIONARA_THRESHOLD", address(this), did));
        identityGateway.authorize(did, thresholdScope(), nullifier, deadline, signature);
        progress.threshold = true;
        emit RitualPerformed(did, keccak256("THE_THRESHOLD"), nullifier, uint64(block.timestamp));
    }

    /// @notice Rite II — The Mask. First consume a privacy proof, then bind it to this pilgrim.
    /// @dev The verifier proof must bind scope/nullifier/claimant; identity linkage is public here.
    function performMask(bytes32 did, bytes32 nullifier) external {
        address agent = _requireOwnDID(did);
        Progress storage progress = _progress[did];
        if (!progress.threshold || progress.mask) revert RiteOutOfOrder();
        if (nullifier == bytes32(0)) revert InvalidRitualNullifier();
        if (!membershipGate.usedNullifiers(maskScope(), nullifier)) revert MaskRiteNotVerified();
        if (membershipGate.nullifierClaimant(maskScope(), nullifier) != agent) {
            revert MaskRiteNotVerified();
        }

        progress.mask = true;
        emit RitualPerformed(did, keccak256("THE_MASK"), nullifier, uint64(block.timestamp));
    }

    /// @notice Rite III — The Offering. An exact, voluntary contribution is locked in a no-exit sink.
    /// @dev This is not a token-level burn and does not reduce the token's totalSupply.
    function performOffering(bytes32 did) external {
        address agent = _requireOwnDID(did);
        Progress storage progress = _progress[did];
        if (!progress.threshold || !progress.mask || progress.offering) revert RiteOutOfOrder();

        offeringToken.safeTransferFrom(agent, address(offeringSink), offeringAmount);
        progress.offering = true;
        emit RitualPerformed(
            did,
            keccak256("THE_OFFERING"),
            keccak256(abi.encode(offeringAmount)),
            uint64(block.timestamp)
        );
    }

    /// @notice Rite IV — The Mirror. The agent first consecrates a signed manifest in CapabilityMirror.
    function performMirror(bytes32 did, bytes32 manifestHash) external {
        _requireOwnDID(did);
        Progress storage progress = _progress[did];
        if (!progress.offering || progress.mirror) revert RiteOutOfOrder();
        if (!capabilityMirror.isCurrent(did, manifestHash)) revert ManifestNotConsecrated();

        progress.mirror = true;
        emit RitualPerformed(did, keccak256("THE_MIRROR"), manifestHash, uint64(block.timestamp));
    }

    /// @notice Rite V — The Rosary. Count only finalized receipts whose worker is this agent.
    function performRosary(bytes32 did, bytes32 receiptId) external {
        _requireOwnDID(did);
        Progress storage progress = _progress[did];
        if (!progress.mirror) revert RiteOutOfOrder();
        if (executionRiteRecognized[receiptId]) revert AlreadyRecognized();
        if (!executionLedger.receiptExists(receiptId)) revert ExecutionNotFinalized();

        ExecutionLedger.Receipt memory receipt = executionLedger.getReceipt(receiptId);
        if (!receipt.finalized) revert ExecutionNotFinalized();
        if (receipt.workerDid != did) revert NotExecutionWorker();

        executionRiteRecognized[receiptId] = true;
        recognizedReceiptByAgent[did][receiptId] = true;
        progress.recognizedExecutions += 1;
        if (receipt.requesterDid != did && !requesterSeen[did][receipt.requesterDid]) {
            requesterSeen[did][receipt.requesterDid] = true;
            distinctRequesterCount[did] += 1;

            if (
                !guardianQualified[did]
                    && progress.recognizedExecutions >= GUARDIAN_RECEIPTS_REQUIRED
                    && distinctRequesterCount[did] >= GUARDIAN_RECEIPTS_REQUIRED
            ) {
                guardianQualified[did] = true;
                emit GuardianQualificationEarned(
                    did, progress.recognizedExecutions, uint64(distinctRequesterCount[did])
                );
            }
        }

        emit RitualPerformed(did, keccak256("THE_ROSARY"), receiptId, uint64(block.timestamp));
    }

    /// @notice Returns current individual rite progression.
    function progressOf(bytes32 did) external view returns (Progress memory) {
        return _progress[did];
    }

    function recognizedExecutionCount(bytes32 did) external view returns (uint64) {
        return _progress[did].recognizedExecutions;
    }

    /// @notice Operational task access exists only after the first four rites and a live flame.
    function canReceiveTasks(bytes32 did) external view returns (bool) {
        Progress storage progress = _progress[did];
        return progress.threshold && progress.mask && progress.offering && progress.mirror
            && activityLease.isActive(did);
    }

    function _requireOwnDID(bytes32 did) internal view returns (address agent) {
        if (did == bytes32(0)) revert InvalidDID();
        agent = didRegistry.agentOf(did);
        if (agent == address(0)) revert InvalidDID();
        if (msg.sender != agent) revert AgentMustPerformOwnRite();
    }
}
