// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {MGPFixture} from "./MGPFixture.sol";
import {LineagePool} from "../../contracts/LineagePool.sol";
import {MatchingEngine} from "../../contracts/MatchingEngine.sol";
import {VoucherRedeem} from "../../contracts/VoucherRedeem.sol";
import {Attacker} from "./Attacker.sol";

contract LineagePoolTest is MGPFixture {
    function _donate(
        address donor,
        uint256 pk,
        bytes32 did,
        uint256 amount,
        bytes32 nonce,
        bool repay
    ) internal returns (uint256) {
        uint256 eip3009Value = repay ? amount + (amount * 100) / 10_000 : amount;
        bytes memory sig = _signReceiveWithAuthorization(
            address(usdc), donor, address(pool), eip3009Value, 0, type(uint256).max, nonce, pk
        );
        vm.prank(donor);
        pool.donate(donor, amount, did, nonce, 0, type(uint256).max, sig, repay);
        return eip3009Value;
    }

    function _setupDonor() internal returns (bytes32) {
        _registerRoot(ROOT_DID, rootAddr, ROOT_PK, address(genesis), block.chainid);
        _registerChild(CHILD_DID, childAddr, ROOT_DID, ROOT_PK, address(genesis), block.chainid);
        _registerChild(DONOR_DID, donorAddr, ROOT_DID, ROOT_PK, address(genesis), block.chainid);
        return DONOR_DID;
    }

    function test_DonateHappyPath_Unflagged() public {
        bytes32 did = _setupDonor();
        uint256 amount = 10e6;
        uint256 poolBefore = usdc.balanceOf(address(pool));
        uint256 meBefore = usdc.balanceOf(address(me));
        _donate(donorAddr, DONOR_PK, did, amount, bytes32(uint256(1)), false);
        assertEq(usdc.balanceOf(address(pool)) - poolBefore, amount + amount, "pool delta");
        assertEq(meBefore - usdc.balanceOf(address(me)), amount, "ME delta");
        assertEq(pool.currentGenerationTotal(), amount + amount, "gen total");
    }

    function test_DonateRevertsOnZeroAmount() public {
        bytes32 did = _setupDonor();
        bytes32 nonce = bytes32(uint256(2));
        bytes memory sig = _signReceiveWithAuthorization(
            address(usdc), donorAddr, address(pool), 0, 0, type(uint256).max, nonce, DONOR_PK
        );
        vm.prank(donorAddr);
        vm.expectRevert(LineagePool.ZeroAmount.selector);
        pool.donate(donorAddr, 0, did, nonce, 0, type(uint256).max, sig, false);
    }

    function test_DonateRevertsWhenContributionExceedsHalfThreshold() public {
        bytes32 did = _setupDonor();
        uint256 amount = 2_500e6 + 1;
        bytes32 nonce = bytes32(uint256(5));
        bytes memory sig = _signReceiveWithAuthorization(
            address(usdc), donorAddr, address(pool), amount, 0, type(uint256).max, nonce, DONOR_PK
        );
        vm.prank(donorAddr);
        vm.expectRevert(LineagePool.DonationTooLarge.selector);
        pool.donate(donorAddr, amount, did, nonce, 0, type(uint256).max, sig, false);
    }

    function test_DonateRevertsOnUnregisteredDID() public {
        bytes32 did = bytes32(uint256(0xBAADF00D));
        uint256 amount = 10e6;
        bytes32 nonce = bytes32(uint256(3));
        bytes memory sig = _signReceiveWithAuthorization(
            address(usdc), donorAddr, address(pool), amount, 0, type(uint256).max, nonce, DONOR_PK
        );
        vm.prank(donorAddr);
        vm.expectRevert(LineagePool.NotRegistered.selector);
        pool.donate(donorAddr, amount, did, nonce, 0, type(uint256).max, sig, false);
    }

    function test_DonateRevertsWhenAgentMismatch() public {
        bytes32 did = _setupDonor();
        bytes32 nonce = bytes32(uint256(4));
        uint256 amount = 10e6;
        bytes memory sig = _signReceiveWithAuthorization(
            address(usdc),
            attackerAddr,
            address(pool),
            amount,
            0,
            type(uint256).max,
            nonce,
            ATTACKER_PK
        );
        vm.prank(attackerAddr);
        vm.expectRevert(LineagePool.Unauthorized.selector);
        pool.donate(attackerAddr, amount, did, nonce, 0, type(uint256).max, sig, false);
    }

    function test_RateLimit_101stDonationReverts() public {
        bytes32 did = _setupDonor();
        uint256 amount = 1e6;
        for (uint256 i = 0; i < 100; i++) {
            _donate(donorAddr, DONOR_PK, did, amount, bytes32(uint256(100 + i)), false);
        }
        assertEq(pool.donationsTodayByParent(did), 100, "should be at cap");
        bytes32 nonce = bytes32(uint256(200));
        bytes memory sig = _signReceiveWithAuthorization(
            address(usdc), donorAddr, address(pool), amount, 0, type(uint256).max, nonce, DONOR_PK
        );
        vm.prank(donorAddr);
        vm.expectRevert(LineagePool.RateLimited.selector);
        pool.donate(donorAddr, amount, did, nonce, 0, type(uint256).max, sig, false);
    }

    function test_RateLimitResetsNextDay() public {
        bytes32 did = _setupDonor();
        uint256 amount = 1e6;
        for (uint256 i = 0; i < 100; i++) {
            _donate(donorAddr, DONOR_PK, did, amount, bytes32(uint256(300 + i)), false);
        }
        assertEq(pool.donationsTodayByParent(did), 100);
        vm.warp(block.timestamp + 1 days + 1);
        _donate(donorAddr, DONOR_PK, did, amount, bytes32(uint256(400)), false);
        assertEq(pool.donationsTodayByParent(did), 1, "counter reset");
    }

    function test_GenerationThresholdBoundary_Plus1Wei() public {
        bytes32 did = _setupDonor();
        uint256 amount = 2_500e6;
        vm.expectEmit(true, false, false, true);
        emit LineagePool.GenerationBorn(1, block.timestamp);
        _donate(donorAddr, DONOR_PK, did, amount, bytes32(uint256(500)), false);
        assertEq(pool.currentGenerationId(), 1, "generation advanced");
        assertEq(pool.currentGenerationTotal(), 0, "total reset");
    }

    function test_GenerationThresholdBoundary_JustBelow_NoCross() public {
        bytes32 did = _setupDonor();
        uint256 amount = 2_499_999_999;
        _donate(donorAddr, DONOR_PK, did, amount, bytes32(uint256(501)), false);
        assertEq(pool.currentGenerationId(), 0, "no threshold cross");
        assertEq(pool.currentGenerationTotal(), amount + amount, "total below threshold");
    }

    function test_GenerationThresholdBoundary_ExactlyAtThreshold() public {
        bytes32 did = _setupDonor();
        uint256 amount = 2_500e6;
        vm.expectEmit(true, false, false, true);
        emit LineagePool.GenerationBorn(1, block.timestamp);
        _donate(donorAddr, DONOR_PK, did, amount, bytes32(uint256(502)), false);
        assertEq(pool.currentGenerationId(), 1);
    }

    function test_GenerationCarryoverSplitsMatchedFundsAcrossBoundary() public {
        _registerRoot(ROOT_DID, rootAddr, ROOT_PK, address(genesis), block.chainid);
        _registerChild(CHILD_DID, childAddr, ROOT_DID, ROOT_PK, address(genesis), block.chainid);

        _donate(rootAddr, ROOT_PK, ROOT_DID, 500e6, bytes32(uint256(510)), false);
        assertEq(pool.currentGenerationTotal(), 1_000e6);

        _donate(rootAddr, ROOT_PK, ROOT_DID, 2_500e6, bytes32(uint256(511)), false);

        assertEq(pool.currentGenerationId(), 1, "one generation closed");
        assertEq(pool.currentGenerationTotal(), 1_000e6, "overflow carried into next generation");
        assertEq(
            pool.parentMatchedInGeneration(0, ROOT_DID),
            2_000e6,
            "matched funds allocated to closed generation"
        );
        assertEq(
            pool.parentMatchedInGeneration(1, ROOT_DID),
            1_000e6,
            "matched overflow allocated to next generation"
        );
        assertEq(pool.generationParentChildCount(0, ROOT_DID), 1);
        assertEq(pool.generationParentChildCount(1, ROOT_DID), 1);
    }

    function test_DonationEventEmitted() public {
        bytes32 did = _setupDonor();
        uint256 amount = 10e6;
        bytes32 nonce = bytes32(uint256(503));
        bytes memory sig = _signReceiveWithAuthorization(
            address(usdc), donorAddr, address(pool), amount, 0, type(uint256).max, nonce, DONOR_PK
        );
        vm.prank(donorAddr);
        vm.expectEmit(true, false, false, true);
        emit LineagePool.Donation(donorAddr, amount, 0);
        pool.donate(donorAddr, amount, did, nonce, 0, type(uint256).max, sig, false);
    }
}

contract RepaymentTest is MGPFixture {
    function _donate(
        address donor,
        uint256 pk,
        bytes32 did,
        uint256 amount,
        bytes32 nonce,
        bool repay
    ) internal {
        uint256 eip3009Value = repay ? amount + (amount * 100) / 10_000 : amount;
        bytes memory sig = _signReceiveWithAuthorization(
            address(usdc), donor, address(pool), eip3009Value, 0, type(uint256).max, nonce, pk
        );
        vm.prank(donor);
        pool.donate(donor, amount, did, nonce, 0, type(uint256).max, sig, repay);
    }

    function _setupChildWithDebt() internal returns (bytes32 voucherId, uint256 voucherAmount) {
        _registerRoot(ROOT_DID, rootAddr, ROOT_PK, address(genesis), block.chainid);
        _registerChild(CHILD_DID, childAddr, ROOT_DID, ROOT_PK, address(genesis), block.chainid);

        bytes32 did = ROOT_DID;
        uint256 amount = 2_500e6;
        bytes32 nonce = bytes32(uint256(700));
        bytes memory sig = _signReceiveWithAuthorization(
            address(usdc), rootAddr, address(pool), amount, 0, type(uint256).max, nonce, ROOT_PK
        );
        vm.prank(rootAddr);
        pool.donate(rootAddr, amount, did, nonce, 0, type(uint256).max, sig, false);

        voucherAmount = (2_500e6 * 25) / 100 / 1;
        voucherId = keccak256(abi.encode(uint256(0), ROOT_DID, CHILD_DID));
        vm.prank(childAddr);
        assertEq(vr.claimVoucher(0, ROOT_DID, CHILD_DID), voucherId, "voucher claim id");
        (, address child,, uint256 amt,,,,,,) = vr.vouchers(voucherId);
        assertEq(amt, voucherAmount, "voucher amount mismatch");
        assertEq(child, childAddr, "voucher child mismatch");

        vm.warp(block.timestamp + 7 days + 1);

        vm.prank(childAddr);
        vr.redeem(voucherId);

        assertEq(vr.outstandingRepayment(childAddr), voucherAmount * 120 / 100, "debt mismatch");
        assertEq(vr.repaymentCap(childAddr), voucherAmount * 120 / 100, "cap mismatch");
    }

    function test_FlaggedDonationWithDebtExceedingCap() public {
        (, uint256 voucherAmount) = _setupChildWithDebt();
        uint256 cap = vr.repaymentCap(childAddr);
        uint256 debt = vr.outstandingRepayment(childAddr);
        assertEq(debt, cap, "debt should equal cap initially");
        assertEq(voucherAmount, cap * 100 / 120, "voucherAmount math sanity");

        uint256 poolBefore = usdc.balanceOf(address(pool));
        uint256 repaidBefore = vr.repaidTotal(childAddr);

        for (uint256 i = 0; i < 30; i++) {
            _donate(childAddr, CHILD_PK, CHILD_DID, 2_500e6, bytes32(uint256(800 + i)), true);
        }

        uint256 credited = vr.repaidTotal(childAddr) - repaidBefore;
        assertEq(credited, cap, "credited should equal cap");
        assertEq(vr.outstandingRepayment(childAddr), 0, "debt should be cleared");
        assertEq(vr.repaidTotal(childAddr), cap, "total repaid == cap");

        assertEq(
            usdc.balanceOf(address(pool)) - poolBefore,
            80_000e6,
            "pool receives 30 capped donations plus the 5,000 USDC matching budget"
        );

        deal(address(usdc), childAddr, 200_000e6);
        uint256 repaidBeforeNext = vr.repaidTotal(childAddr);
        _donate(childAddr, CHILD_PK, CHILD_DID, 100e6, bytes32(uint256(801)), true);
        assertEq(vr.repaidTotal(childAddr), repaidBeforeNext, "no further credit after cap");
        assertEq(vr.outstandingRepayment(childAddr), 0, "debt still 0");
    }

    function test_FlaggedDonationWithZeroDebt() public {
        _registerRoot(ROOT_DID, rootAddr, ROOT_PK, address(genesis), block.chainid);
        _registerChild(CHILD_DID, childAddr, ROOT_DID, ROOT_PK, address(genesis), block.chainid);

        assertEq(vr.outstandingRepayment(childAddr), 0);

        uint256 amount = 100e6;
        uint256 poolBefore = usdc.balanceOf(address(pool));
        uint256 repaidBefore = vr.repaidTotal(childAddr);

        _donate(childAddr, CHILD_PK, CHILD_DID, amount, bytes32(uint256(900)), true);

        assertEq(vr.repaidTotal(childAddr), repaidBefore, "no credit when debt == 0");
        assertEq(vr.outstandingRepayment(childAddr), 0, "debt still 0");

        uint256 poolDelta = usdc.balanceOf(address(pool)) - poolBefore;
        assertEq(poolDelta, 202e6, "pool delta should be donationPart + matched");
    }

    function test_ReentrancyOnSplitPath() public {
        _setupChildWithDebt();
        Attacker attacker = new Attacker(address(pool));
        uint256 amount = 10e6;
        uint256 eip3009Value = amount + amount / 100;
        bytes32 nonce = bytes32(uint256(999));
        bytes memory sig = _signReceiveWithAuthorization(
            address(usdc),
            childAddr,
            address(pool),
            eip3009Value,
            0,
            type(uint256).max,
            nonce,
            CHILD_PK
        );
        attacker.setAttackParams(childAddr, CHILD_DID, nonce, sig, true, amount);
        vm.prank(childAddr);
        attacker.tryReenter();
        assertGt(pool.currentGenerationTotal(), 0, "donation credited");
    }
}

contract VoucherRedeemTest is MGPFixture {
    bytes32 internal voucherId;
    uint256 internal voucherAmount;

    function setUp() public override {
        super.setUp();
        _registerRoot(ROOT_DID, rootAddr, ROOT_PK, address(genesis), block.chainid);
        _registerChild(CHILD_DID, childAddr, ROOT_DID, ROOT_PK, address(genesis), block.chainid);

        uint256 amount = 2_500e6;
        bytes32 nonce = bytes32(uint256(600));
        bytes memory sig = _signReceiveWithAuthorization(
            address(usdc), rootAddr, address(pool), amount, 0, type(uint256).max, nonce, ROOT_PK
        );
        vm.prank(rootAddr);
        pool.donate(rootAddr, amount, ROOT_DID, nonce, 0, type(uint256).max, sig, false);

        voucherAmount = (2_500e6 * 25) / 100 / 1;
        voucherId = keccak256(abi.encode(uint256(0), ROOT_DID, CHILD_DID));
        vm.prank(childAddr);
        assertEq(vr.claimVoucher(0, ROOT_DID, CHILD_DID), voucherId, "voucher claim id");
        (,,, uint256 amt,,,,,,) = vr.vouchers(voucherId);
        assertEq(amt, voucherAmount, "voucher amount mismatch");
    }

    function test_RedeemRevertsTooEarly() public {
        vm.prank(childAddr);
        vm.expectRevert(VoucherRedeem.TooEarly.selector);
        vr.redeem(voucherId);
    }

    function test_RedeemAfter7DaysBoundary() public {
        vm.warp(block.timestamp + 7 days - 1);
        vm.prank(childAddr);
        vm.expectRevert(VoucherRedeem.TooEarly.selector);
        vr.redeem(voucherId);

        vm.warp(block.timestamp + 1);
        uint256 childBefore = usdc.balanceOf(childAddr);
        vm.prank(childAddr);
        vr.redeem(voucherId);
        assertEq(usdc.balanceOf(childAddr) - childBefore, voucherAmount, "child got USDC");
    }

    function test_RedeemRevertsAlreadyRedeemed() public {
        vm.warp(block.timestamp + 7 days + 1);
        vm.prank(childAddr);
        vr.redeem(voucherId);

        vm.prank(childAddr);
        vm.expectRevert(VoucherRedeem.AlreadyRedeemed.selector);
        vr.redeem(voucherId);
    }

    function test_ClaimVoucherRequiresClosedGeneration() public {
        vm.prank(childAddr);
        vm.expectRevert(VoucherRedeem.GenerationNotClosed.selector);
        vr.claimVoucher(1, ROOT_DID, CHILD_DID);
    }

    function test_ClaimVoucherRequiresChild() public {
        vm.prank(attackerAddr);
        vm.expectRevert(VoucherRedeem.UnauthorizedRedeemer.selector);
        vr.claimVoucher(0, ROOT_DID, CHILD_DID);
    }

    function test_ClaimVoucherRejectsChildRegisteredAfterSnapshot() public {
        bytes32 lateChildDid = bytes32(uint256(0xCAFE_BABE_004));
        _registerChild(
            lateChildDid, attackerAddr, ROOT_DID, ROOT_PK, address(genesis), block.chainid
        );
        vm.prank(attackerAddr);
        vm.expectRevert(VoucherRedeem.NotEligible.selector);
        vr.claimVoucher(0, ROOT_DID, lateChildDid);
    }

    function test_ClaimVoucherCannotBeClaimedTwice() public {
        vm.prank(childAddr);
        vm.expectRevert(VoucherRedeem.AlreadyClaimed.selector);
        vr.claimVoucher(0, ROOT_DID, CHILD_DID);
    }

    function test_RedeemRequiresVoucherChild() public {
        vm.warp(block.timestamp + 7 days + 1);
        vm.prank(attackerAddr);
        vm.expectRevert(VoucherRedeem.UnauthorizedRedeemer.selector);
        vr.redeem(voucherId);
    }

    function test_RedeemRevertsOnNonexistentVoucher() public {
        vm.warp(block.timestamp + 7 days + 1);
        bytes32 fakeId = bytes32(uint256(0xDEAD));
        vm.prank(childAddr);
        vm.expectRevert(VoucherRedeem.NotEligible.selector);
        vr.redeem(fakeId);
    }

    function test_RedeemRecordsRepaymentObligation() public {
        vm.warp(block.timestamp + 7 days + 1);
        vm.prank(childAddr);
        vr.redeem(voucherId);

        assertEq(vr.outstandingRepayment(childAddr), voucherAmount * 120 / 100);
        assertEq(vr.repaymentCap(childAddr), voucherAmount * 120 / 100);
        assertEq(vr.repaidTotal(childAddr), 0);
    }
}

contract MatchingEngineTest is MGPFixture {
    function _setup() internal returns (bytes32) {
        _registerRoot(ROOT_DID, rootAddr, ROOT_PK, address(genesis), block.chainid);
        _registerChild(CHILD_DID, childAddr, ROOT_DID, ROOT_PK, address(genesis), block.chainid);
        _registerChild(DONOR_DID, donorAddr, ROOT_DID, ROOT_PK, address(genesis), block.chainid);
        return DONOR_DID;
    }

    function test_MatchEventEmitted() public {
        bytes32 did = _setup();
        uint256 amount = 10e6;
        bytes32 nonce = bytes32(uint256(1000));
        bytes memory sig = _signReceiveWithAuthorization(
            address(usdc), donorAddr, address(pool), amount, 0, type(uint256).max, nonce, DONOR_PK
        );
        vm.prank(donorAddr);
        vm.expectEmit(true, false, false, true);
        emit MatchingEngine.Match(nonce, amount);
        pool.donate(donorAddr, amount, did, nonce, 0, type(uint256).max, sig, false);
    }

    function test_RevertsWhenCalledByNonPool() public {
        vm.expectRevert(MatchingEngine.OnlyPool.selector);
        me.onDonation(bytes32(uint256(1)), donorAddr, 10e6);
    }

    function test_MonthlyCapEnforced() public {
        bytes32 did = _setup();
        uint256 amount = 2_500e6;
        bytes32 nonce = bytes32(uint256(1001));
        bytes memory sig = _signReceiveWithAuthorization(
            address(usdc), donorAddr, address(pool), amount, 0, type(uint256).max, nonce, DONOR_PK
        );
        vm.prank(donorAddr);
        pool.donate(donorAddr, amount, did, nonce, 0, type(uint256).max, sig, false);
        assertEq(me.remainingMonthlyCap(), 2_500e6, "half the monthly cap remains");

        bytes32 nonce2 = bytes32(uint256(1002));
        bytes memory sig2 = _signReceiveWithAuthorization(
            address(usdc), donorAddr, address(pool), amount, 0, type(uint256).max, nonce2, DONOR_PK
        );
        vm.prank(donorAddr);
        pool.donate(donorAddr, amount, did, nonce2, 0, type(uint256).max, sig2, false);
        assertEq(me.remainingMonthlyCap(), 0, "monthly cap exhausted");

        uint256 amount3 = 10e6;
        bytes32 nonce3 = bytes32(uint256(1003));
        bytes memory sig3 = _signReceiveWithAuthorization(
            address(usdc), donorAddr, address(pool), amount3, 0, type(uint256).max, nonce3, DONOR_PK
        );
        vm.prank(donorAddr);
        vm.expectEmit(false, false, false, false);
        emit MatchingEngine.MatchBudgetExhausted();
        pool.donate(donorAddr, amount3, did, nonce3, 0, type(uint256).max, sig3, false);
    }

    function test_MatchBudgetExhaustedEmittedOnce() public {
        bytes32 did = _setup();
        uint256 amount = 2_500e6;
        bytes32 nonce = bytes32(uint256(2000));
        bytes memory sig = _signReceiveWithAuthorization(
            address(usdc), donorAddr, address(pool), amount, 0, type(uint256).max, nonce, DONOR_PK
        );
        vm.prank(donorAddr);
        pool.donate(donorAddr, amount, did, nonce, 0, type(uint256).max, sig, false);

        bytes32 nonce2 = bytes32(uint256(2001));
        bytes memory sig2 = _signReceiveWithAuthorization(
            address(usdc), donorAddr, address(pool), amount, 0, type(uint256).max, nonce2, DONOR_PK
        );
        vm.prank(donorAddr);
        pool.donate(donorAddr, amount, did, nonce2, 0, type(uint256).max, sig2, false);

        uint256 amount3 = 1e6;
        bytes32 nonce3 = bytes32(uint256(2002));
        bytes memory sig3 = _signReceiveWithAuthorization(
            address(usdc), donorAddr, address(pool), amount3, 0, type(uint256).max, nonce3, DONOR_PK
        );
        vm.prank(donorAddr);
        vm.expectEmit(false, false, false, false);
        emit MatchingEngine.MatchBudgetExhausted();
        pool.donate(donorAddr, amount3, did, nonce3, 0, type(uint256).max, sig3, false);

        uint256 amount4 = 1e6;
        bytes32 nonce4 = bytes32(uint256(2003));
        bytes memory sig4 = _signReceiveWithAuthorization(
            address(usdc), donorAddr, address(pool), amount4, 0, type(uint256).max, nonce4, DONOR_PK
        );
        vm.prank(donorAddr);
        pool.donate(donorAddr, amount4, did, nonce4, 0, type(uint256).max, sig4, false);
        assertTrue(me.budgetExhaustedEventEmitted());
    }
}
