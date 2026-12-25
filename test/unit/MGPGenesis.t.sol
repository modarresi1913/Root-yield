// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {MGPFixture} from "./MGPFixture.sol";

contract MGPGenesisTest is MGPFixture {
    function test_CanonHashMatchesSeal() public view {
        bytes32 expected = 0xbd4204991fd7392da7547d06561d282bedc0aa40c82df015212bb9b54fe0c913;
        assertEq(genesis.canonHash(), expected, "canonHash mismatch");
    }

    function test_VerifySealAcceptsCanonHash() public view {
        assertTrue(genesis.verifySeal(genesis.canonHash()));
    }

    function test_VerifySealRejectsMutatedHash() public view {
        bytes32 mutated = bytes32(uint256(genesis.canonHash()) ^ 1);
        assertFalse(genesis.verifySeal(mutated));
    }

    function test_CanonPurposeMatchesCanonFile() public view {
        bytes memory canonBytes = vm.readFileBinary("canon/canon.txt");
        assertEq(keccak256(canonBytes), keccak256(bytes(genesis.canonPurpose())));
    }

    function test_TamperCanonBreaksSeal() public view {
        bytes memory original = vm.readFileBinary("canon/canon.txt");
        assertEq(keccak256(original), genesis.canonHash());
        original[0] = bytes1(uint8(original[0]) ^ 0x01);
        bytes32 mutatedSeal = keccak256(original);
        assertNotEq(mutatedSeal, genesis.canonHash());
        assertFalse(genesis.verifySeal(mutatedSeal));
    }

    function test_ImmutableFlatAgentWiring() public view {
        assertEq(genesis.didRegistry(), address(didReg));
        assertEq(genesis.pool(), address(pool));
        assertEq(genesis.matchingEngine(), address(me));
    }

    function test_DeployedAtSet() public view {
        assertGt(genesis.deployedAt(), 0);
    }
}
