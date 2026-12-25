// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {MGPFixture} from "./MGPFixture.sol";
import {IdentityExecutionGateway} from "../../contracts/IdentityExecutionGateway.sol";
import {PrivacyMembershipGate} from "../../contracts/PrivacyMembershipGate.sol";
import {ActivityLease} from "../../contracts/ActivityLease.sol";
import {IAgentMembershipVerifier} from "../../contracts/interfaces/IAgentMembershipVerifier.sol";

contract MockMembershipVerifier is IAgentMembershipVerifier {
    function verifyMembership(
        bytes calldata proof,
        bytes32 scope,
        bytes32 nullifier,
        address claimant
    ) external pure returns (bool) {
        return keccak256(abi.encode(scope, nullifier, claimant)) == abi.decode(proof, (bytes32));
    }
}

contract RitualIdentityTest is MGPFixture {
    IdentityExecutionGateway internal gateway;
    ActivityLease internal lease;
    PrivacyMembershipGate internal privateGate;

    function setUp() public override {
        super.setUp();
        _registerAgent(AGENT_A_DID, agentA, AGENT_A_PK);
        gateway = new IdentityExecutionGateway(address(didReg));
        lease = new ActivityLease(address(didReg));
        MockMembershipVerifier verifier = new MockMembershipVerifier();
        privateGate = new PrivacyMembershipGate(address(verifier));
    }

    function test_Eip712AuthorizationConsumesNonceAndNullifier() public {
        bytes32 scope = keccak256("mcp:execute:research");
        bytes32 nullifier = keccak256("agent-a:scope-1");
        uint256 deadline = block.timestamp + 10 minutes;
        bytes32 digest = gateway.authorizationDigest(AGENT_A_DID, scope, nullifier, 0, deadline);
        (uint8 v, bytes32 r, bytes32 s) = vm.sign(AGENT_A_PK, digest);
        bytes memory signature = abi.encodePacked(r, s, v);

        vm.prank(attackerAddr);
        uint256 usedNonce =
            gateway.authorize(AGENT_A_DID, scope, nullifier, deadline, signature);

        assertEq(usedNonce, 0);
        assertEq(gateway.nonces(AGENT_A_DID), 1);
        assertTrue(gateway.usedNullifiers(scope, nullifier));
    }

    function test_RevertOnAuthorizationReplay() public {
        bytes32 scope = keccak256("task:private");
        bytes32 nullifier = keccak256("nullifier:one");
        uint256 deadline = block.timestamp + 5 minutes;
        bytes32 digest = gateway.authorizationDigest(AGENT_A_DID, scope, nullifier, 0, deadline);
        (uint8 v, bytes32 r, bytes32 s) = vm.sign(AGENT_A_PK, digest);
        bytes memory signature = abi.encodePacked(r, s, v);
        gateway.authorize(AGENT_A_DID, scope, nullifier, deadline, signature);

        vm.expectRevert(IdentityExecutionGateway.NullifierAlreadyUsed.selector);
        gateway.authorize(AGENT_A_DID, scope, nullifier, deadline, signature);
    }

    function test_RevertOnExpiredAuthorization() public {
        bytes32 scope = keccak256("task:expired");
        bytes32 nullifier = keccak256("nullifier:expired");
        uint256 deadline = block.timestamp - 1;
        vm.expectRevert(IdentityExecutionGateway.AuthorizationExpired.selector);
        gateway.authorize(AGENT_A_DID, scope, nullifier, deadline, hex"");
    }

    function test_PrivateMembershipProofIsClaimantBoundAndOneTime() public {
        bytes32 scope = keccak256("private-task-class");
        bytes32 nullifier = keccak256("member-scope-nullifier");
        bytes memory proof = abi.encode(keccak256(abi.encode(scope, nullifier, agentA)));

        vm.prank(agentA);
        privateGate.consume(scope, nullifier, proof);
        assertTrue(privateGate.usedNullifiers(scope, nullifier));
        assertEq(privateGate.nullifierClaimant(scope, nullifier), agentA);

        vm.prank(agentA);
        vm.expectRevert(PrivacyMembershipGate.NullifierAlreadyUsed.selector);
        privateGate.consume(scope, nullifier, proof);
    }

    function test_RevertWhenMembershipProofIsRelayedForWrongClaimant() public {
        bytes32 scope = keccak256("private-task-class");
        bytes32 nullifier = keccak256("member-scope-nullifier");
        bytes memory proof = abi.encode(keccak256(abi.encode(scope, nullifier, agentA)));

        vm.prank(agentB);
        vm.expectRevert(PrivacyMembershipGate.InvalidMembershipProof.selector);
        privateGate.consume(scope, nullifier, proof);
    }

    function test_HeartbeatExpiresWithoutDeletingIdentity() public {
        vm.prank(agentA);
        lease.heartbeat(AGENT_A_DID, 1 days);

        assertTrue(lease.isActive(AGENT_A_DID));
        vm.warp(block.timestamp + 1 days + 1);
        assertFalse(lease.isActive(AGENT_A_DID));
        assertTrue(didReg.isRegistered(AGENT_A_DID));
    }

    function test_OnlyAgentCanRenewOwnLease() public {
        vm.prank(attackerAddr);
        vm.expectRevert(ActivityLease.UnauthorizedAgent.selector);
        lease.heartbeat(AGENT_A_DID, 1 days);
    }
}
