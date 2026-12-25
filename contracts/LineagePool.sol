// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {IERC20} from "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import {SafeERC20} from "@openzeppelin/contracts/token/ERC20/utils/SafeERC20.sol";
import {ReentrancyGuard} from "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import {IEIP3009} from "./interfaces/IEIP3009.sol";
import {IDIDRegistry} from "./interfaces/IDIDRegistry.sol";
import {IMatchingEngine} from "./interfaces/IMatchingEngine.sol";
import {IVoucherRedeem} from "./interfaces/IVoucherRedeem.sol";

/// @title LineagePool — continuous contribution ledger with per-contribution eligibility.
contract LineagePool is ReentrancyGuard {
    using SafeERC20 for IERC20;

    address public immutable genesis;
    address public immutable usdc;
    address public immutable didRegistry;
    address public immutable matchingEngine;
    address public immutable voucherRedeem;

    uint256 public constant MAX_EFFECTIVE_CONTRIBUTION = 2_500e6;
    uint256 public constant PER_PARENT_DAILY_LIMIT = 100;
    uint256 public constant DAY = 1 days;
    uint16 public constant REPAYMENT_BPS = 100;

    struct Contribution {
        bytes32 parentDid;
        uint256 matchedAmount;
        uint64 contributedAt;
        uint32 eligibleChildCount;
    }

    uint256 public contributionCount;
    mapping(uint256 => Contribution) public contributions;
    mapping(bytes32 => uint256) public donationsTodayByParent;
    mapping(bytes32 => uint256) public lastDonationDayByParent;

    event Donation(address indexed agent, uint256 amount, uint256 indexed contributionId);
    event ContributionRecorded(
        uint256 indexed contributionId,
        bytes32 indexed parentDid,
        uint256 matchedAmount,
        uint32 eligibleChildCount,
        uint64 contributedAt
    );

    error NotRegistered();
    error RateLimited();
    error ZeroAmount();
    error Unauthorized();
    error ContributionTooLarge();

    constructor(
        address genesis_,
        address usdc_,
        address didRegistry_,
        address matchingEngine_,
        address voucherRedeem_
    ) {
        genesis = genesis_;
        usdc = usdc_;
        didRegistry = didRegistry_;
        matchingEngine = matchingEngine_;
        voucherRedeem = voucherRedeem_;
        IERC20(usdc_).forceApprove(voucherRedeem_, type(uint256).max);
    }

    function donate(
        address from,
        uint256 amount,
        bytes32 did,
        bytes32 nonceGroup,
        uint256 validAfter,
        uint256 validBefore,
        bytes calldata signature,
        bool repay
    ) external nonReentrant {
        if (amount == 0) revert ZeroAmount();
        address agent = IDIDRegistry(didRegistry).agentOf(did);
        if (agent == address(0)) revert NotRegistered();
        if (agent != from) revert Unauthorized();

        uint256 day = block.timestamp / DAY;
        if (lastDonationDayByParent[did] != day) {
            lastDonationDayByParent[did] = day;
            donationsTodayByParent[did] = 0;
        }
        if (donationsTodayByParent[did] >= PER_PARENT_DAILY_LIMIT) revert RateLimited();
        donationsTodayByParent[did] += 1;

        uint256 authorizedAmount = amount;
        if (repay) authorizedAmount = amount + (amount * REPAYMENT_BPS) / 10_000;

        IEIP3009(usdc).receiveWithAuthorization(
            from, address(this), authorizedAmount, validAfter, validBefore, nonceGroup, signature
        );

        uint256 repaymentPart = authorizedAmount - amount;
        uint256 credited = 0;
        if (repay && repaymentPart > 0) {
            uint256 debt = IVoucherRedeem(voucherRedeem).outstandingRepayment(from);
            credited = repaymentPart < debt ? repaymentPart : debt;
            if (credited > 0) IVoucherRedeem(voucherRedeem).onRepaymentDonation(from, credited);
        }

        uint256 donationPart = authorizedAmount - credited;
        if (donationPart > MAX_EFFECTIVE_CONTRIBUTION) revert ContributionTooLarge();

        IMatchingEngine(matchingEngine).onDonation(nonceGroup, from, donationPart);
        uint256 matched = IMatchingEngine(matchingEngine).lastMatchAmount();

        // Eligibility is frozen independently for this contribution, not for a time period.
        uint256 children = IDIDRegistry(didRegistry).childCountOf(did);
        if (children > type(uint32).max) revert ContributionTooLarge();

        uint256 id = contributionCount;
        contributions[id] = Contribution({
            parentDid: did,
            matchedAmount: matched,
            contributedAt: uint64(block.timestamp),
            eligibleChildCount: uint32(children)
        });
        contributionCount = id + 1;

        emit Donation(from, donationPart, id);
        emit ContributionRecorded(id, did, matched, uint32(children), uint64(block.timestamp));
    }

    function poolBalance() external view returns (uint256) {
        return IERC20(usdc).balanceOf(address(this));
    }
}
