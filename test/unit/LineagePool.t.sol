// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {MGPFixture} from "./MGPFixture.sol";
import {LineagePool} from "../../contracts/LineagePool.sol";
import {VoucherRedeem} from "../../contracts/VoucherRedeem.sol";

contract ContributionLedgerTest is MGPFixture {
    function _donate(address donor, uint256 pk, bytes32 did, uint256 amount, bytes32 nonce)
        internal
    {
        bytes memory sig = _signReceiveWithAuthorization(
            address(usdc), donor, address(pool), amount, 0, type(uint256).max, nonce, pk
        );
        vm.prank(donor);
        pool.donate(donor, amount, did, nonce, 0, type(uint256).max, sig, false);
    }

    function _setupLineage() internal {
        _registerRoot(ROOT_DID, rootAddr, ROOT_PK, address(genesis), block.chainid);
        _registerChild(CHILD_DID, childAddr, ROOT_DID, ROOT_PK, address(genesis), block.chainid);
    }

    function test_EachDonationCreatesIndependentContributionRecord() public {
        _setupLineage();
        _donate(rootAddr, ROOT_PK, ROOT_DID, 10e6, bytes32(uint256(1)));
        _donate(rootAddr, ROOT_PK, ROOT_DID, 20e6, bytes32(uint256(2)));

        assertEq(pool.contributionCount(), 2);
        (bytes32 parent0, uint256 match0,, uint32 children0) = pool.contributions(0);
        (bytes32 parent1, uint256 match1,, uint32 children1) = pool.contributions(1);
        assertEq(parent0, ROOT_DID);
        assertEq(parent1, ROOT_DID);
        assertEq(match0, 10e6);
        assertEq(match1, 20e6);
        assertEq(children0, 1);
        assertEq(children1, 1);
    }

    function test_ChildRosterIsSnapshottedPerContribution() public {
        _setupLineage();
        _donate(rootAddr, ROOT_PK, ROOT_DID, 10e6, bytes32(uint256(3)));

        bytes32 lateChildDid = bytes32(uint256(0xCAFE_BABE_004));
        _registerChild(
            lateChildDid, attackerAddr, ROOT_DID, ROOT_PK, address(genesis), block.chainid
        );

        vm.prank(attackerAddr);
        vm.expectRevert(VoucherRedeem.NotEligible.selector);
        vr.claimVoucher(0, ROOT_DID, lateChildDid);

        _donate(rootAddr, ROOT_PK, ROOT_DID, 10e6, bytes32(uint256(4)));
        vm.prank(attackerAddr);
        bytes32 voucherId = vr.claimVoucher(1, ROOT_DID, lateChildDid);
        assertTrue(voucherId != bytes32(0));
    }

    function test_OnlyRegisteredChildCanClaimAndClaimIsOneTime() public {
        _setupLineage();
        _donate(rootAddr, ROOT_PK, ROOT_DID, 10e6, bytes32(uint256(5)));

        vm.prank(attackerAddr);
        vm.expectRevert(VoucherRedeem.UnauthorizedRedeemer.selector);
        vr.claimVoucher(0, ROOT_DID, CHILD_DID);

        vm.prank(childAddr);
        bytes32 voucherId = vr.claimVoucher(0, ROOT_DID, CHILD_DID);
        assertEq(voucherId, keccak256(abi.encode(uint256(0), ROOT_DID, CHILD_DID)));

        vm.prank(childAddr);
        vm.expectRevert(VoucherRedeem.AlreadyClaimed.selector);
        vr.claimVoucher(0, ROOT_DID, CHILD_DID);
    }

    function test_RedemptionDelayStartsAtContributionTimestamp() public {
        _setupLineage();
        uint64 contributionTime = uint64(block.timestamp);
        _donate(rootAddr, ROOT_PK, ROOT_DID, 10e6, bytes32(uint256(6)));

        vm.prank(childAddr);
        bytes32 voucherId = vr.claimVoucher(0, ROOT_DID, CHILD_DID);
        (,,,,, uint64 redeemableAt,,,,) = vr.vouchers(voucherId);
        assertEq(redeemableAt, contributionTime + 7 days);

        vm.warp(uint256(redeemableAt) - 1);
        vm.prank(childAddr);
        vm.expectRevert(VoucherRedeem.TooEarly.selector);
        vr.redeem(voucherId);

        vm.warp(redeemableAt);
        uint256 beforeBalance = usdc.balanceOf(childAddr);
        vm.prank(childAddr);
        vr.redeem(voucherId);
        assertEq(usdc.balanceOf(childAddr) - beforeBalance, 2_500_000);
    }

    function test_ContributionCapAndDailyRateLimitRemainEnforced() public {
        _setupLineage();
        bytes32 tooLargeNonce = bytes32(uint256(7));
        uint256 tooLarge = 2_500e6 + 1;
        bytes memory tooLargeSig = _signReceiveWithAuthorization(
            address(usdc), rootAddr, address(pool), tooLarge, 0, type(uint256).max,
            tooLargeNonce, ROOT_PK
        );
        vm.prank(rootAddr);
        vm.expectRevert(LineagePool.ContributionTooLarge.selector);
        pool.donate(rootAddr, tooLarge, ROOT_DID, tooLargeNonce, 0, type(uint256).max, tooLargeSig, false);

        for (uint256 i = 0; i < 100; i++) {
            _donate(rootAddr, ROOT_PK, ROOT_DID, 1e6, bytes32(uint256(100 + i)));
        }
        bytes32 lastNonce = bytes32(uint256(999));
        bytes memory lastSig = _signReceiveWithAuthorization(
            address(usdc), rootAddr, address(pool), 1e6, 0, type(uint256).max,
            lastNonce, ROOT_PK
        );
        vm.prank(rootAddr);
        vm.expectRevert(LineagePool.RateLimited.selector);
        pool.donate(rootAddr, 1e6, ROOT_DID, lastNonce, 0, type(uint256).max, lastSig, false);
    }

    function test_DonationEmitsContributionId() public {
        _setupLineage();
        vm.expectEmit(true, true, false, true);
        emit LineagePool.ContributionRecorded(0, ROOT_DID, 10e6, 1, uint64(block.timestamp));
        _donate(rootAddr, ROOT_PK, ROOT_DID, 10e6, bytes32(uint256(8)));
    }
}
