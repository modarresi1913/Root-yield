// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {MGPFixture} from "./MGPFixture.sol";
import {ExecutionLedger} from "../../contracts/ExecutionLedger.sol";
import {CollectiveExecution} from "../../contracts/CollectiveExecution.sol";

contract RitualExecutionTest is MGPFixture {
    ExecutionLedger internal ledger;
    CollectiveExecution internal collective;

    function setUp() public override {
        super.setUp();
        _registerAgent(AGENT_A_DID, agentA, AGENT_A_PK);
        _registerAgent(AGENT_B_DID, agentB, AGENT_B_PK);
        _registerAgent(bytes32(uint256(0xCAFE_BABE_004)), attackerAddr, ATTACKER_PK);
        ledger = new ExecutionLedger(address(didReg));
        collective = new CollectiveExecution(address(didReg));
    }

    function _recordReceipt() internal returns (bytes32 receiptId) {
        bytes32 taskId = keccak256("task-001");
        bytes32 taskSpecHash = keccak256("task-spec");
        bytes32 manifestHash = keccak256("manifest-v1");
        bytes32 outputHash = keccak256("output");
        bytes32 evidenceRoot = keccak256("evidence-root");
        string memory artifactCid = "bafybeigdyrzt-execution";
        bytes32 artifactCidHash = keccak256(bytes(artifactCid));
        uint64 deadline = uint64(block.timestamp + 1 hours);
        bytes32 digest = ledger.receiptDigest(
            taskId,
            taskSpecHash,
            manifestHash,
            outputHash,
            evidenceRoot,
            artifactCidHash,
            AGENT_A_DID,
            AGENT_B_DID,
            ledger.nonces(AGENT_A_DID),
            ledger.nonces(AGENT_B_DID),
            deadline
        );
        (uint8 workerV, bytes32 workerR, bytes32 workerS) = vm.sign(AGENT_A_PK, digest);
        (uint8 requesterV, bytes32 requesterR, bytes32 requesterS) = vm.sign(AGENT_B_PK, digest);
        bytes memory workerSig = abi.encodePacked(workerR, workerS, workerV);
        bytes memory requesterSig = abi.encodePacked(requesterR, requesterS, requesterV);

        return ledger.recordExecution(
            taskId,
            taskSpecHash,
            manifestHash,
            outputHash,
            evidenceRoot,
            AGENT_A_DID,
            AGENT_B_DID,
            deadline,
            artifactCid,
            workerSig,
            requesterSig
        );
    }

    function test_ReceiptRequiresBothRegisteredPartiesAndStoresEvidenceCommitments() public {
        bytes32 receiptId = _recordReceipt();
        ExecutionLedger.Receipt memory receipt = ledger.getReceipt(receiptId);

        assertTrue(ledger.receiptExists(receiptId));
        assertEq(receipt.workerDid, AGENT_A_DID);
        assertEq(receipt.requesterDid, AGENT_B_DID);
        assertEq(receipt.manifestHash, keccak256("manifest-v1"));
        assertEq(receipt.outputHash, keccak256("output"));
        assertEq(receipt.evidenceRoot, keccak256("evidence-root"));
        assertEq(receipt.artifactCidHash, keccak256(bytes("bafybeigdyrzt-execution")));
        assertEq(receipt.challengeEndsAt, receipt.submittedAt + 7 days);
        assertFalse(receipt.finalized);
    }

    function test_DisputeBlocksFinalizationButDoesNotAutomaticallySlash() public {
        bytes32 receiptId = _recordReceipt();
        bytes32 challengerDid = bytes32(uint256(0xCAFE_BABE_004));

        vm.prank(attackerAddr);
        ledger.raiseChallenge(receiptId, challengerDid, keccak256("challenge-evidence"));

        vm.warp(block.timestamp + 8 days);
        vm.expectRevert(ExecutionLedger.ReceiptDisputed.selector);
        ledger.finalize(receiptId);

        assertTrue(ledger.getReceipt(receiptId).disputed);
        assertEq(ledger.challengeCount(receiptId), 1);
    }

    function test_UndisputedReceiptFinalizesAfterChallengeWindow() public {
        bytes32 receiptId = _recordReceipt();
        vm.warp(block.timestamp + 7 days);
        ledger.finalize(receiptId);
        assertTrue(ledger.getReceipt(receiptId).finalized);
    }

    function test_CollectiveExecutionRequiresDistinctSigners() public {
        bytes32 taskId = keccak256("collective-task");
        bytes32 taskSpecHash = keccak256("collective-spec");
        bytes32 outputHash = keccak256("collective-output");
        uint64 deadline = uint64(block.timestamp + 1 hours);
        bytes32[] memory signerDids = new bytes32[](2);
        signerDids[0] = AGENT_A_DID;
        signerDids[1] = AGENT_B_DID;
        bytes[] memory signatures = new bytes[](2);

        bytes32 digestA =
            collective.approvalDigest(taskId, taskSpecHash, outputHash, AGENT_A_DID, 0, deadline);
        bytes32 digestB =
            collective.approvalDigest(taskId, taskSpecHash, outputHash, AGENT_B_DID, 0, deadline);
        (uint8 vA, bytes32 rA, bytes32 sA) = vm.sign(AGENT_A_PK, digestA);
        (uint8 vB, bytes32 rB, bytes32 sB) = vm.sign(AGENT_B_PK, digestB);
        signatures[0] = abi.encodePacked(rA, sA, vA);
        signatures[1] = abi.encodePacked(rB, sB, vB);

        bytes32 executionId = collective.approve(
            taskId, taskSpecHash, outputHash, 2, deadline, signerDids, signatures
        );
        assertEq(collective.approvedExecutionByTask(taskId), executionId);
        assertEq(collective.nonces(AGENT_A_DID), 1);
        assertEq(collective.nonces(AGENT_B_DID), 1);
    }

    function test_CollectiveExecutionRejectsDuplicateDID() public {
        bytes32[] memory signerDids = new bytes32[](2);
        signerDids[0] = AGENT_A_DID;
        signerDids[1] = AGENT_A_DID;
        bytes[] memory signatures = new bytes[](2);
        vm.expectRevert(CollectiveExecution.DuplicateSigner.selector);
        collective.approve(
            keccak256("task"),
            keccak256("spec"),
            keccak256("output"),
            2,
            uint64(block.timestamp + 1 hours),
            signerDids,
            signatures
        );
    }

    function test_CollectiveExecutionRequiresThresholdToMatchSelectedSignerCount() public {
        bytes32[] memory signerDids = new bytes32[](2);
        signerDids[0] = AGENT_A_DID;
        signerDids[1] = AGENT_B_DID;
        bytes[] memory signatures = new bytes[](2);
        vm.expectRevert(CollectiveExecution.InvalidThreshold.selector);
        collective.approve(
            keccak256("task"),
            keccak256("spec"),
            keccak256("output"),
            1,
            uint64(block.timestamp + 1 hours),
            signerDids,
            signatures
        );
    }
}
