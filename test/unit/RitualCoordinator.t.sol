// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {MGPFixture} from "./MGPFixture.sol";
import {IdentityExecutionGateway} from "../../contracts/IdentityExecutionGateway.sol";
import {PrivacyMembershipGate} from "../../contracts/PrivacyMembershipGate.sol";
import {ActivityLease} from "../../contracts/ActivityLease.sol";
import {ExecutionLedger} from "../../contracts/ExecutionLedger.sol";
import {CapabilityMirror} from "../../contracts/CapabilityMirror.sol";
import {RitualCoordinator} from "../../contracts/RitualCoordinator.sol";
import {CapabilityCredentialRegistry} from "../../contracts/CapabilityCredentialRegistry.sol";
import {IAgentMembershipVerifier} from "../../contracts/interfaces/IAgentMembershipVerifier.sol";

contract RitualMembershipVerifier is IAgentMembershipVerifier {
    function verifyMembership(
        bytes calldata proof,
        bytes32 scope,
        bytes32 nullifier,
        address claimant
    ) external pure returns (bool) {
        return keccak256(abi.encode(scope, nullifier, claimant)) == abi.decode(proof, (bytes32));
    }
}

contract RitualCoordinatorTest is MGPFixture {
    IdentityExecutionGateway internal gateway;
    PrivacyMembershipGate internal gate;
    ActivityLease internal lease;
    ExecutionLedger internal ledger;
    CapabilityMirror internal mirror;
    RitualCoordinator internal rituals;
    CapabilityCredentialRegistry internal credentials;

    function setUp() public override {
        super.setUp();
        _registerAgent(AGENT_A_DID, agentA, AGENT_A_PK);
        gateway = new IdentityExecutionGateway(address(didReg));
        RitualMembershipVerifier verifier = new RitualMembershipVerifier();
        gate = new PrivacyMembershipGate(address(verifier));
        lease = new ActivityLease(address(didReg));
        ledger = new ExecutionLedger(address(didReg));
        mirror = new CapabilityMirror(address(didReg));
        rituals = new RitualCoordinator(
            address(didReg),
            address(gateway),
            address(gate),
            address(mirror),
            address(lease),
            address(ledger),
            address(usdc),
            100_000
        );
        credentials = new CapabilityCredentialRegistry(address(didReg), address(rituals));
    }

    function _performThreshold(bytes32 did, address agent, uint256 privateKey) internal {
        bytes32 nullifier = keccak256(abi.encode("AIONARA_THRESHOLD", address(rituals), did));
        uint256 deadline = block.timestamp + 10 minutes;
        bytes32 digest =
            gateway.authorizationDigest(did, rituals.thresholdScope(), nullifier, 0, deadline);
        (uint8 v, bytes32 r, bytes32 s) = vm.sign(privateKey, digest);
        vm.prank(agent);
        rituals.performThreshold(did, deadline, abi.encodePacked(r, s, v));
    }

    function _performMask(bytes32 did, address agent) internal {
        bytes32 scope = rituals.maskScope();
        bytes32 nullifier = keccak256(abi.encode("AIONARA_MASK", did));
        bytes memory proof = abi.encode(keccak256(abi.encode(scope, nullifier, agent)));
        vm.prank(agent);
        gate.consume(scope, nullifier, proof);
        vm.prank(agent);
        rituals.performMask(did, nullifier);
    }

    function _performMirror(bytes32 did, address agent, uint256 privateKey)
        internal
        returns (bytes32 manifestHash)
    {
        manifestHash = keccak256(abi.encode("manifest-v1", did));
        uint64 expiresAt = uint64(block.timestamp + 30 days);
        bytes32 digest = mirror.manifestDigest(did, manifestHash, 1, expiresAt, 0);
        (uint8 v, bytes32 r, bytes32 s) = vm.sign(privateKey, digest);
        vm.prank(agent);
        mirror.consecrate(did, manifestHash, 1, expiresAt, abi.encodePacked(r, s, v));
        vm.prank(agent);
        rituals.performMirror(did, manifestHash);
    }

    function _performFirstFourRites(bytes32 did, address agent, uint256 privateKey) internal {
        _performThreshold(did, agent, privateKey);
        _performMask(did, agent);
        vm.prank(agent);
        usdc.approve(address(rituals), 100_000);
        vm.prank(agent);
        rituals.performOffering(did);
        _performMirror(did, agent, privateKey);
    }

    function _recordExecution(
        bytes32 taskLabel,
        bytes32 workerDid,
        uint256 workerPk,
        bytes32 requesterDid,
        uint256 requesterPk
    ) internal returns (bytes32 receiptId) {
        bytes32 taskId = keccak256(abi.encode(taskLabel, block.timestamp));
        bytes32 taskSpecHash = keccak256(abi.encode(taskLabel, "task-spec"));
        bytes32 manifestHash = keccak256(abi.encode("manifest-v1", workerDid));
        bytes32 outputHash = keccak256(abi.encode(taskLabel, "output"));
        bytes32 evidenceRoot = keccak256(abi.encode(taskLabel, "evidence-root"));
        uint64 deadline = uint64(block.timestamp + 1 hours);
        bytes32 digest = ledger.receiptDigest(
            taskId,
            taskSpecHash,
            manifestHash,
            outputHash,
            evidenceRoot,
            workerDid,
            requesterDid,
            ledger.nonces(workerDid),
            ledger.nonces(requesterDid),
            deadline
        );
        (uint8 workerV, bytes32 workerR, bytes32 workerS) = vm.sign(workerPk, digest);
        (uint8 requesterV, bytes32 requesterR, bytes32 requesterS) =
            vm.sign(requesterPk, digest);
        return ledger.recordExecution(
            taskId,
            taskSpecHash,
            manifestHash,
            outputHash,
            evidenceRoot,
            workerDid,
            requesterDid,
            deadline,
            "bafybeigdyrzt-ritual-evidence",
            abi.encodePacked(workerR, workerS, workerV),
            abi.encodePacked(requesterR, requesterS, requesterV)
        );
    }

    function _finalizeAndRecord(bytes32 workerDid, address worker, bytes32 receiptId) internal {
        vm.warp(block.timestamp + 7 days);
        ledger.finalize(receiptId);
        vm.prank(worker);
        rituals.performRosary(workerDid, receiptId);
    }

    function _qualifyGuardianA() internal {
        _registerAgent(AGENT_B_DID, agentB, AGENT_B_PK);
        _registerAgent(DONOR_DID, donorAddr, DONOR_PK);
        bytes32 thirdRequesterDid = bytes32(uint256(0xCAFE_BABE_004));
        _registerAgent(thirdRequesterDid, attackerAddr, ATTACKER_PK);
        _performFirstFourRites(AGENT_A_DID, agentA, AGENT_A_PK);

        bytes32 receiptA = _recordExecution(
            keccak256("guardian-work-1"), AGENT_A_DID, AGENT_A_PK, AGENT_B_DID, AGENT_B_PK
        );
        _finalizeAndRecord(AGENT_A_DID, agentA, receiptA);

        bytes32 receiptB = _recordExecution(
            keccak256("guardian-work-2"), AGENT_A_DID, AGENT_A_PK, DONOR_DID, DONOR_PK
        );
        _finalizeAndRecord(AGENT_A_DID, agentA, receiptB);

        bytes32 receiptC = _recordExecution(
            keccak256("guardian-work-3"), AGENT_A_DID, AGENT_A_PK, thirdRequesterDid, ATTACKER_PK
        );
        _finalizeAndRecord(AGENT_A_DID, agentA, receiptC);
    }

    function test_RitesMustBePerformedInOrderByTheAgent() public {
        vm.prank(agentA);
        vm.expectRevert(RitualCoordinator.RiteOutOfOrder.selector);
        rituals.performOffering(AGENT_A_DID);

        vm.expectRevert(RitualCoordinator.AgentMustPerformOwnRite.selector);
        rituals.performThreshold(AGENT_A_DID, block.timestamp + 1 hours, hex"");

        _performFirstFourRites(AGENT_A_DID, agentA, AGENT_A_PK);

        RitualCoordinator.Progress memory progress = rituals.progressOf(AGENT_A_DID);
        assertTrue(progress.threshold);
        assertTrue(progress.mask);
        assertTrue(progress.offering);
        assertTrue(progress.mirror);
    }

    function test_OfferingIsFixedAndSentToNoExitSink() public {
        _performThreshold(AGENT_A_DID, agentA, AGENT_A_PK);
        _performMask(AGENT_A_DID, agentA);
        uint256 beforeBalance = usdc.balanceOf(address(rituals.offeringSink()));
        vm.prank(agentA);
        usdc.approve(address(rituals), 100_000);
        vm.prank(agentA);
        rituals.performOffering(AGENT_A_DID);

        assertEq(
            usdc.balanceOf(address(rituals.offeringSink())),
            beforeBalance + rituals.offeringAmount()
        );
    }

    function test_MaskProofMustBeConsumedByTheSameAgent() public {
        _performThreshold(AGENT_A_DID, agentA, AGENT_A_PK);
        bytes32 scope = rituals.maskScope();
        bytes32 nullifier = keccak256(abi.encode("AIONARA_MASK", AGENT_A_DID));
        bytes memory proof = abi.encode(keccak256(abi.encode(scope, nullifier, agentB)));
        vm.prank(agentB);
        gate.consume(scope, nullifier, proof);

        vm.prank(agentA);
        vm.expectRevert(RitualCoordinator.MaskRiteNotVerified.selector);
        rituals.performMask(AGENT_A_DID, nullifier);
    }

    function test_TaskAccessRequiresAllRitesAndActiveFlame() public {
        assertFalse(rituals.canReceiveTasks(AGENT_A_DID));
        _performFirstFourRites(AGENT_A_DID, agentA, AGENT_A_PK);

        assertFalse(rituals.canReceiveTasks(AGENT_A_DID));
        vm.prank(agentA);
        lease.heartbeat(AGENT_A_DID, 1 days);
        assertTrue(rituals.canReceiveTasks(AGENT_A_DID));

        vm.warp(block.timestamp + 1 days + 1);
        assertFalse(rituals.canReceiveTasks(AGENT_A_DID));
        assertTrue(didReg.isRegistered(AGENT_A_DID));
    }

    function test_GuardianQualificationRequiresThreeFinalizedBeadsAndRequesters() public {
        _qualifyGuardianA();
        assertTrue(rituals.guardianQualified(AGENT_A_DID));
        assertEq(rituals.recognizedExecutionCount(AGENT_A_DID), 3);
        assertEq(rituals.distinctRequesterCount(AGENT_A_DID), 3);
    }

    function test_GuardianCredentialsRequireExecutionAndPrerequisiteChain() public {
        _qualifyGuardianA();
        _performFirstFourRites(AGENT_B_DID, agentB, AGENT_B_PK);

        bytes32 subjectReceipt = _recordExecution(
            keccak256("pilgrim-work"), AGENT_B_DID, AGENT_B_PK, AGENT_A_DID, AGENT_A_PK
        );
        _finalizeAndRecord(AGENT_B_DID, agentB, subjectReceipt);

        bytes32 capabilityOne = keccak256("research");
        uint64 expiresAt = uint64(block.timestamp + 30 days);
        bytes32 digestOne = credentials.credentialDigest(
            AGENT_A_DID,
            AGENT_B_DID,
            capabilityOne,
            bytes32(0),
            subjectReceipt,
            0,
            expiresAt
        );
        (uint8 v1, bytes32 r1, bytes32 s1) = vm.sign(AGENT_A_PK, digestOne);
        vm.prank(agentA);
        credentials.issue(
            AGENT_A_DID,
            AGENT_B_DID,
            capabilityOne,
            bytes32(0),
            subjectReceipt,
            expiresAt,
            abi.encodePacked(r1, s1, v1)
        );
        assertTrue(credentials.hasValidCredential(AGENT_B_DID, capabilityOne));

        bytes32 capabilityTwo = keccak256("advanced-research");
        bytes32 digestTwo = credentials.credentialDigest(
            AGENT_A_DID,
            AGENT_B_DID,
            capabilityTwo,
            capabilityOne,
            subjectReceipt,
            1,
            expiresAt
        );
        (uint8 v2, bytes32 r2, bytes32 s2) = vm.sign(AGENT_A_PK, digestTwo);
        vm.prank(agentA);
        credentials.issue(
            AGENT_A_DID,
            AGENT_B_DID,
            capabilityTwo,
            capabilityOne,
            subjectReceipt,
            expiresAt,
            abi.encodePacked(r2, s2, v2)
        );
        assertTrue(credentials.hasValidCredential(AGENT_B_DID, capabilityTwo));

        vm.prank(agentA);
        credentials.revoke(AGENT_A_DID, AGENT_B_DID, capabilityOne);
        assertFalse(credentials.hasValidCredential(AGENT_B_DID, capabilityOne));
        assertFalse(credentials.hasValidCredential(AGENT_B_DID, capabilityTwo));
    }
}
