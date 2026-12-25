// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {IERC20} from "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import {SafeERC20} from "@openzeppelin/contracts/token/ERC20/utils/SafeERC20.sol";
import {ReentrancyGuard} from "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import {IEIP3009} from "./interfaces/IEIP3009.sol";
import {IDIDRegistry} from "./interfaces/IDIDRegistry.sol";
import {IMatchingEngine} from "./interfaces/IMatchingEngine.sol";

/// @title ContributionPool — shared public-good pool for all independent agents.
contract ContributionPool is ReentrancyGuard {
    using SafeERC20 for IERC20;

    address public immutable genesis;
    address public immutable usdc;
    address public immutable didRegistry;
    address public immutable matchingEngine;

    uint256 public constant MAX_CONTRIBUTION = 2_500e6;
    uint256 public constant PER_AGENT_DAILY_LIMIT = 100;
    uint256 public constant DAY = 1 days;

    struct Contribution {
        bytes32 donorDid;
        uint256 donatedAmount;
        uint256 matchedAmount;
        uint64 contributedAt;
    }

    uint256 public contributionCount;
    mapping(uint256 => Contribution) public contributions;
    mapping(bytes32 => uint256) public donationsTodayByAgent;
    mapping(bytes32 => uint256) public lastDonationDayByAgent;

    event Donation(
        address indexed agent,
        bytes32 indexed donorDid,
        uint256 amount,
        uint256 matchedAmount,
        uint256 indexed contributionId,
        uint64 contributedAt
    );

    error NotRegistered();
    error RateLimited();
    error ZeroAmount();
    error Unauthorized();
    error ContributionTooLarge();

    constructor(address genesis_, address usdc_, address didRegistry_, address matchingEngine_) {
        genesis = genesis_;
        usdc = usdc_;
        didRegistry = didRegistry_;
        matchingEngine = matchingEngine_;
    }

    /// @notice Make a voluntary donation to the common pool. There are no claims or payouts.
    function donate(
        address from,
        uint256 amount,
        bytes32 did,
        bytes32 nonceGroup,
        uint256 validAfter,
        uint256 validBefore,
        bytes calldata signature
    ) external nonReentrant {
        if (amount == 0) revert ZeroAmount();
        if (amount > MAX_CONTRIBUTION) revert ContributionTooLarge();
        address agent = IDIDRegistry(didRegistry).agentOf(did);
        if (agent == address(0)) revert NotRegistered();
        if (agent != from || msg.sender != from) revert Unauthorized();

        uint256 day = block.timestamp / DAY;
        if (lastDonationDayByAgent[did] != day) {
            lastDonationDayByAgent[did] = day;
            donationsTodayByAgent[did] = 0;
        }
        if (donationsTodayByAgent[did] >= PER_AGENT_DAILY_LIMIT) revert RateLimited();
        donationsTodayByAgent[did] += 1;

        IEIP3009(usdc)
            .receiveWithAuthorization(
                from, address(this), amount, validAfter, validBefore, nonceGroup, signature
            );

        IMatchingEngine(matchingEngine).onDonation(nonceGroup, from, amount);
        uint256 matched = IMatchingEngine(matchingEngine).lastMatchAmount();

        uint256 id = contributionCount;
        contributions[id] = Contribution({
            donorDid: did,
            donatedAmount: amount,
            matchedAmount: matched,
            contributedAt: uint64(block.timestamp)
        });
        contributionCount = id + 1;

        emit Donation(from, did, amount, matched, id, uint64(block.timestamp));
    }

    function poolBalance() external view returns (uint256) {
        return IERC20(usdc).balanceOf(address(this));
    }
}
