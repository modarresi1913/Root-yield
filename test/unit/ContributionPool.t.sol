// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {MGPFixture} from "./MGPFixture.sol";
import {ContributionPool} from "../../contracts/ContributionPool.sol";
import {DIDRegistry} from "../../contracts/DIDRegistry.sol";

contract ContributionPoolTest is MGPFixture {
    function _donate(address donor, uint256 pk, bytes32 did, uint256 amount, bytes32 nonce)
        internal
    {
        bytes memory sig = _signReceiveWithAuthorization(
            address(usdc), donor, address(pool), amount, 0, type(uint256).max, nonce, pk
        );
        vm.prank(donor);
        pool.donate(donor, amount, did, nonce, 0, type(uint256).max, sig);
    }

    function test_AllAgentsRegisterIndependentlyWithoutParentOrRootCap() public {
        for (uint256 i = 0; i < 8; i++) {
            uint256 pk = 0xA11CE_100 + i;
            address agent = vm.addr(pk);
            bytes32 did = bytes32(uint256(0xA10_000 + i));
            _registerAgent(did, agent, pk);
            assertTrue(didReg.isRegistered(did));
            assertEq(didReg.agentOf(did), agent);
        }
    }

    function test_AgentRegistrationRequiresItsOwnSignatureAndCaller() public {
        bytes memory sig = _signAgentRegistration(
            ROOT_DID, rootAddr, address(genesis), block.chainid, ROOT_PK
        );
        vm.prank(attackerAddr);
        vm.expectRevert(DIDRegistry.UnauthorizedCaller.selector);
        didReg.register(ROOT_DID, rootAddr, sig);

        bytes memory forged = _signAgentRegistration(
            ROOT_DID, rootAddr, address(genesis), block.chainid, ATTACKER_PK
        );
        vm.prank(rootAddr);
        vm.expectRevert(DIDRegistry.InvalidSignature.selector);
        didReg.register(ROOT_DID, rootAddr, forged);
    }

    function test_DonationCreatesIndependentPermanentRecord() public {
        _registerAgent(ROOT_DID, rootAddr, ROOT_PK);
        _donate(rootAddr, ROOT_PK, ROOT_DID, 10e6, bytes32(uint256(1)));
        _donate(rootAddr, ROOT_PK, ROOT_DID, 20e6, bytes32(uint256(2)));

        assertEq(pool.contributionCount(), 2);
        (bytes32 did0, uint256 amount0, uint256 match0,) = pool.contributions(0);
        (bytes32 did1, uint256 amount1, uint256 match1,) = pool.contributions(1);
        assertEq(did0, ROOT_DID);
        assertEq(did1, ROOT_DID);
        assertEq(amount0, 10e6);
        assertEq(amount1, 20e6);
        assertEq(match0, 10e6);
        assertEq(match1, 20e6);
        assertEq(pool.poolBalance(), 60e6);
    }

    function test_AnyRegisteredAgentCanDonateToSameCommonPool() public {
        _registerAgent(ROOT_DID, rootAddr, ROOT_PK);
        _registerAgent(CHILD_DID, childAddr, CHILD_PK);
        _registerAgent(DONOR_DID, donorAddr, DONOR_PK);

        _donate(rootAddr, ROOT_PK, ROOT_DID, 10e6, bytes32(uint256(11)));
        _donate(childAddr, CHILD_PK, CHILD_DID, 15e6, bytes32(uint256(12)));
        _donate(donorAddr, DONOR_PK, DONOR_DID, 20e6, bytes32(uint256(13)));

        assertEq(pool.contributionCount(), 3);
        assertEq(pool.poolBalance(), 90e6);
        (bytes32 did0,,,) = pool.contributions(0);
        (bytes32 did1,,,) = pool.contributions(1);
        (bytes32 did2,,,) = pool.contributions(2);
        assertEq(did0, ROOT_DID);
        assertEq(did1, CHILD_DID);
        assertEq(did2, DONOR_DID);
    }

    function test_UnregisteredAgentCannotDonate() public {
        bytes memory sig = _signReceiveWithAuthorization(
            address(usdc), attackerAddr, address(pool), 1e6, 0, type(uint256).max,
            bytes32(uint256(20)), ATTACKER_PK
        );
        vm.prank(attackerAddr);
        vm.expectRevert(ContributionPool.NotRegistered.selector);
        pool.donate(attackerAddr, 1e6, bytes32(uint256(0xBAD)), bytes32(uint256(20)), 0,
            type(uint256).max, sig);
    }

    function test_ContributionCapAndDailyRateLimitRemainEnforced() public {
        _registerAgent(ROOT_DID, rootAddr, ROOT_PK);
        uint256 tooLarge = 2_500e6 + 1;
        bytes32 tooLargeNonce = bytes32(uint256(30));
        bytes memory tooLargeSig = _signReceiveWithAuthorization(
            address(usdc), rootAddr, address(pool), tooLarge, 0, type(uint256).max,
            tooLargeNonce, ROOT_PK
        );
        vm.prank(rootAddr);
        vm.expectRevert(ContributionPool.ContributionTooLarge.selector);
        pool.donate(rootAddr, tooLarge, ROOT_DID, tooLargeNonce, 0, type(uint256).max, tooLargeSig);

        for (uint256 i = 0; i < 100; i++) {
            _donate(rootAddr, ROOT_PK, ROOT_DID, 1e6, bytes32(uint256(100 + i)));
        }
        bytes32 lastNonce = bytes32(uint256(999));
        bytes memory lastSig = _signReceiveWithAuthorization(
            address(usdc), rootAddr, address(pool), 1e6, 0, type(uint256).max,
            lastNonce, ROOT_PK
        );
        vm.prank(rootAddr);
        vm.expectRevert(ContributionPool.RateLimited.selector);
        pool.donate(rootAddr, 1e6, ROOT_DID, lastNonce, 0, type(uint256).max, lastSig);
    }

    function test_DonationDoesNotCreateClaimOrRewardRights() public {
        _registerAgent(ROOT_DID, rootAddr, ROOT_PK);
        _donate(rootAddr, ROOT_PK, ROOT_DID, 10e6, bytes32(uint256(40)));
        assertEq(pool.contributionCount(), 1);
        assertEq(pool.poolBalance(), 20e6);
        // ContributionPool deliberately exposes no claim, voucher, redeem, or agent payout method.
    }
}
