// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {MGPFixture} from "./MGPFixture.sol";
import {DIDRegistry} from "../../contracts/DIDRegistry.sol";

contract DIDRegistryTest is MGPFixture {
    function test_RegisterIndependentAgent() public {
        bytes memory sig =
            _signAgentRegistration(ROOT_DID, rootAddr, address(genesis), block.chainid, ROOT_PK);
        vm.prank(rootAddr);
        vm.expectEmit(true, true, false, true);
        emit DIDRegistry.AgentRegistered(ROOT_DID, rootAddr, uint64(block.timestamp));
        didReg.register(ROOT_DID, rootAddr, sig);

        assertTrue(didReg.isRegistered(ROOT_DID));
        assertEq(didReg.agentOf(ROOT_DID), rootAddr);
        assertEq(didReg.registeredAtOf(ROOT_DID), uint64(block.timestamp));
    }

    function test_RegistrationIsPermissionlessAndHasNoHierarchy() public {
        for (uint256 i = 0; i < 12; i++) {
            uint256 pk = 0xA11CE_100 + i;
            address agent = vm.addr(pk);
            bytes32 did = bytes32(uint256(0xD1D_000 + i));
            _registerAgent(did, agent, pk);
            assertTrue(didReg.isRegistered(did));
        }
    }

    function test_RevertOnAlreadyRegistered() public {
        _registerAgent(ROOT_DID, rootAddr, ROOT_PK);
        bytes memory sig =
            _signAgentRegistration(ROOT_DID, rootAddr, address(genesis), block.chainid, ROOT_PK);
        vm.prank(rootAddr);
        vm.expectRevert(DIDRegistry.AlreadyRegistered.selector);
        didReg.register(ROOT_DID, rootAddr, sig);
    }

    function test_RevertOnInvalidSignature() public {
        bytes memory badSig =
            _signAgentRegistration(ROOT_DID, rootAddr, address(genesis), block.chainid, CHILD_PK);
        vm.prank(rootAddr);
        vm.expectRevert(DIDRegistry.InvalidSignature.selector);
        didReg.register(ROOT_DID, rootAddr, badSig);
    }

    function test_RevertWhenAnotherAgentSubmitsRegistration() public {
        bytes memory sig =
            _signAgentRegistration(ROOT_DID, rootAddr, address(genesis), block.chainid, ROOT_PK);
        vm.prank(attackerAddr);
        vm.expectRevert(DIDRegistry.UnauthorizedCaller.selector);
        didReg.register(ROOT_DID, rootAddr, sig);
    }

    function test_RevertOnZeroDID() public {
        bytes memory sig = _signAgentRegistration(
            bytes32(0), rootAddr, address(genesis), block.chainid, ROOT_PK
        );
        vm.prank(rootAddr);
        vm.expectRevert(DIDRegistry.InvalidDID.selector);
        didReg.register(bytes32(0), rootAddr, sig);
    }

    function test_RevertOnZeroAgent() public {
        bytes memory sig = _signAgentRegistration(
            ROOT_DID, address(0), address(genesis), block.chainid, ROOT_PK
        );
        vm.prank(rootAddr);
        vm.expectRevert(DIDRegistry.InvalidAgent.selector);
        didReg.register(ROOT_DID, address(0), sig);
    }
}
