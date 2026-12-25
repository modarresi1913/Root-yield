// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Test} from "forge-std/Test.sol";
import {MGPGenesis} from "../../contracts/MGPGenesis.sol";
import {DIDRegistry} from "../../contracts/DIDRegistry.sol";
import {ContributionPool} from "../../contracts/ContributionPool.sol";
import {MatchingEngine} from "../../contracts/MatchingEngine.sol";
import {MockUSDC} from "../../contracts/mock/MockUSDC.sol";
import {MGPHandler} from "./MGPHandler.sol";

contract CanonInvariantTest is Test {
    MGPGenesis internal genesis;
    DIDRegistry internal didReg;
    ContributionPool internal pool;
    MatchingEngine internal me;
    MockUSDC internal usdc;
    MGPHandler internal handler;

    function setUp() public {
        uint64 startNonce = vm.getNonce(address(this));
        address expectedDR = vm.computeCreateAddress(address(this), startNonce + 1);
        address expectedME = vm.computeCreateAddress(address(this), startNonce + 2);
        address expectedPool = vm.computeCreateAddress(address(this), startNonce + 3);
        address expectedGenesis = vm.computeCreateAddress(address(this), startNonce + 4);
        address expectedHandler = vm.computeCreateAddress(address(this), startNonce + 5);

        usdc = new MockUSDC();
        deal(address(usdc), expectedME, 5_000e6);
        didReg = new DIDRegistry(expectedGenesis, block.chainid);
        require(address(didReg) == expectedDR);
        me = new MatchingEngine(expectedGenesis, address(usdc), expectedPool);
        require(address(me) == expectedME);
        pool = new ContributionPool(expectedGenesis, address(usdc), address(didReg), address(me));
        require(address(pool) == expectedPool);
        genesis = new MGPGenesis(address(didReg), address(pool), address(me));
        require(address(genesis) == expectedGenesis);

        handler = new MGPHandler(genesis, didReg, pool, me, usdc);
        require(address(handler) == expectedHandler);
        targetContract(address(handler));
    }

    function invariant_poolBalanceEqualsAllDonationsAndMatches() public view {
        assertEq(pool.poolBalance(), handler.totalDonated() + handler.totalMatched());
    }

    function invariant_everySuccessfulDonationHasOneRecord() public view {
        assertEq(pool.contributionCount(), handler.successfulDonations());
    }

    function invariant_matchWithinMonthlyCap() public view {
        uint256 epoch = block.timestamp / 30 days;
        assertLe(me.monthlyMatchedTotal(epoch), 5_000e6);
    }

    function invariant_matchBudgetNeverIncreases() public view {
        assertLe(me.matchBudgetRemaining(), 5_000e6);
    }

    function invariant_dailyLimitHoldsForEveryAgent() public view {
        uint256 day = block.timestamp / 1 days;
        for (uint256 i = 0; i < handler.agentCount(); i++) {
            address agent = handler.agents(i);
            bytes32 did = handler.didOf(agent);
            if (pool.lastDonationDayByAgent(did) == day) {
                assertLe(pool.donationsTodayByAgent(did), 100);
            }
        }
    }

    function invariant_sealMatchesCanon() public view {
        bytes32 canonFromContract = genesis.canonHash();
        bytes32 canonFromFile = keccak256(vm.readFileBinary("canon/canon.txt"));
        assertEq(canonFromContract, canonFromFile);
        assertTrue(genesis.verifySeal(canonFromContract));
        assertFalse(genesis.verifySeal(bytes32(uint256(canonFromContract) ^ 1)));
    }
}
