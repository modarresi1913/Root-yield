// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Test, console2} from "forge-std/Test.sol";
import {MGPGenesis} from "../../contracts/MGPGenesis.sol";
import {DIDRegistry} from "../../contracts/DIDRegistry.sol";
import {ContributionPool} from "../../contracts/ContributionPool.sol";
import {MatchingEngine} from "../../contracts/MatchingEngine.sol";

contract USDCForkTest is Test {
    address constant BASE_USDC = 0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913;
    uint256 constant BASE_CHAIN_ID = 8453;

    MGPGenesis genesis;
    DIDRegistry didReg;
    ContributionPool pool;
    MatchingEngine matchingEngine;

    modifier onlyOnBaseFork() {
        if (BASE_USDC.code.length == 0) {
            console2.log("USDCForkTest: skipping (no Base fork -- BASE_RPC not set)");
            vm.skip(true, "USDCForkTest: requires BASE_RPC fork");
        }
        _;
    }

    function setUp() public onlyOnBaseFork {
        uint64 startNonce = vm.getNonce(address(this));
        address expectedDR = vm.computeCreateAddress(address(this), startNonce);
        address expectedME = vm.computeCreateAddress(address(this), startNonce + 1);
        address expectedPool = vm.computeCreateAddress(address(this), startNonce + 2);
        address expectedGenesis = vm.computeCreateAddress(address(this), startNonce + 3);

        deal(BASE_USDC, expectedME, 5_000e6);
        didReg = new DIDRegistry(expectedGenesis, BASE_CHAIN_ID);
        require(address(didReg) == expectedDR, "DIDRegistry mismatch");
        matchingEngine = new MatchingEngine(expectedGenesis, BASE_USDC, expectedPool);
        require(address(matchingEngine) == expectedME, "MatchingEngine mismatch");
        pool = new ContributionPool(
            expectedGenesis, BASE_USDC, address(didReg), address(matchingEngine)
        );
        require(address(pool) == expectedPool, "ContributionPool mismatch");
        genesis = new MGPGenesis(address(didReg), address(pool), address(matchingEngine));
        require(address(genesis) == expectedGenesis, "Genesis mismatch");
    }

    function test_EIP3009RealUSDCMetadata() public onlyOnBaseFork {
        (, bytes memory nameData) = BASE_USDC.staticcall(abi.encodeWithSignature("name()"));
        assertEq(abi.decode(nameData, (string)), "USD Coin");
        (, bytes memory decimalsData) = BASE_USDC.staticcall(abi.encodeWithSignature("decimals()"));
        assertEq(abi.decode(decimalsData, (uint8)), 6);
        (, bytes memory masterMinterData) =
            BASE_USDC.staticcall(abi.encodeWithSignature("masterMinter()"));
        address masterMinter = abi.decode(masterMinterData, (address));
        assertTrue(masterMinter != address(0));
    }
}
