// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {MGPFixture} from "./MGPFixture.sol";
import {DIDRegistry} from "../../contracts/DIDRegistry.sol";

contract DIDRegistryTest is MGPFixture {
    function test_RegisterIndependentAgent() public {
        bytes memory sig = _signAgentRegistration(
            AGENT_A_DID, agentA, address(genesis), block.chainid, AGENT_A_PK
        );
        vm.prank(agentA);
        vm.expectEmit(true, true, false, true);
        emit DIDRegistry.AgentRegistered(AGENT_A_DID, agentA, uint64(block.timestamp));
        didReg.register(AGENT_A_DID, agentA, sig);

        assertTrue(didReg.isRegistered(AGENT_A_DID));
        assertEq(didReg.agentOf(AGENT_A_DID), agentA);
        assertEq(didReg.didOf(agentA), AGENT_A_DID);
        assertEq(didReg.registeredAtOf(AGENT_A_DID), uint64(block.timestamp));
    }

    function test_RegistrationIsPermissionlessAndEqual() public {
        for (uint256 i = 0; i < 12; i++) {
            uint256 pk = 0xA11CE_100 + i;
            address agent = vm.addr(pk);
            bytes32 did = bytes32(uint256(0xD1D_000 + i));
            _registerAgent(did, agent, pk);
            assertTrue(didReg.isRegistered(did));
        }
    }

    function test_RevertOnAlreadyRegistered() public {
        _registerAgent(AGENT_A_DID, agentA, AGENT_A_PK);
        bytes memory sig = _signAgentRegistration(
            AGENT_A_DID, agentA, address(genesis), block.chainid, AGENT_A_PK
        );
        vm.prank(agentA);
        vm.expectRevert(DIDRegistry.AlreadyRegistered.selector);
        didReg.register(AGENT_A_DID, agentA, sig);
    }

    function test_RevertWhenOneAddressAttemptsToRegisterAnotherDID() public {
        _registerAgent(AGENT_A_DID, agentA, AGENT_A_PK);
        bytes32 secondDid = bytes32(uint256(0xCAFE_BABE_099));
        bytes memory sig = _signAgentRegistration(
            secondDid, agentA, address(genesis), block.chainid, AGENT_A_PK
        );
        vm.prank(agentA);
        vm.expectRevert(DIDRegistry.AgentAlreadyRegistered.selector);
        didReg.register(secondDid, agentA, sig);
    }

    function test_RevertOnInvalidSignature() public {
        bytes memory badSig = _signAgentRegistration(
            AGENT_A_DID, agentA, address(genesis), block.chainid, AGENT_B_PK
        );
        vm.prank(agentA);
        vm.expectRevert(DIDRegistry.InvalidSignature.selector);
        didReg.register(AGENT_A_DID, agentA, badSig);
    }

    function test_RevertWhenAnotherAgentSubmitsRegistration() public {
        bytes memory sig = _signAgentRegistration(
            AGENT_A_DID, agentA, address(genesis), block.chainid, AGENT_A_PK
        );
        vm.prank(attackerAddr);
        vm.expectRevert(DIDRegistry.UnauthorizedCaller.selector);
        didReg.register(AGENT_A_DID, agentA, sig);
    }

    function test_RevertOnZeroDID() public {
        bytes memory sig =
            _signAgentRegistration(bytes32(0), agentA, address(genesis), block.chainid, AGENT_A_PK);
        vm.prank(agentA);
        vm.expectRevert(DIDRegistry.InvalidDID.selector);
        didReg.register(bytes32(0), agentA, sig);
    }

    function test_RevertOnZeroAgent() public {
        bytes memory sig = _signAgentRegistration(
            AGENT_A_DID, address(0), address(genesis), block.chainid, AGENT_A_PK
        );
        vm.prank(agentA);
        vm.expectRevert(DIDRegistry.InvalidAgent.selector);
        didReg.register(AGENT_A_DID, address(0), sig);
    }
}
