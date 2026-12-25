// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {IERC20} from "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import {SafeERC20} from "@openzeppelin/contracts/token/ERC20/utils/SafeERC20.sol";
import {ReentrancyGuard} from "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import {IMGPGenesis} from "./interfaces/IMGPGenesis.sol";
import {ILineagePool} from "./interfaces/ILineagePool.sol";
import {IDIDRegistry} from "./interfaces/IDIDRegistry.sol";

/// @title VoucherRedeem — issues generation vouchers and pays the registered child
///        after a 7-day delay, with child authorization and on-chain lineage checks.
contract VoucherRedeem is ReentrancyGuard {
    using SafeERC20 for IERC20;

    struct Voucher {
        bytes32 id;
        address child;
        bytes32 parentDid;
        uint256 amount;
        uint64 issuedAt;
        uint64 redeemableAt;
        bool redeemed;
        uint16 repaymentBps;
        uint16 capMultiplier;
        bytes32 childDid;
    }

    address public immutable genesis;
    address public immutable pool;
    address public immutable usdc;
    address public immutable didRegistry;

    uint16 public constant REPAYMENT_BPS = 100;
    uint16 public constant CAP_MULTIPLIER = 120;
    uint64 public constant REDEMPTION_DELAY = 7 days;
    bytes32 public constant EXPECTED_CANON_HASH =
        0x6f28de0a42aaea549b6f46e3dff1dc644bb77f5affce370a1dad25afced13e3d;

    mapping(bytes32 => Voucher) public vouchers;
    mapping(uint256 => uint64) public generationBornAt;
    mapping(uint256 => bool) public generationClosed;
    mapping(bytes32 => bool) public voucherClaimed;
    mapping(address => uint256) public outstandingRepayment;
    mapping(address => uint256) public repaymentCap;
    mapping(address => uint256) public repaidTotal;

    event GenerationClosed(uint256 indexed generationId, uint64 timestamp);
    event VoucherIssued(bytes32 indexed voucherId, address indexed child, uint256 amount);
    event Redeemed(bytes32 indexed voucherId, address indexed redeemer);
    event RepaymentPaid(address indexed child, uint256 amount);

    error OnlyPool();
    error SealMismatch();
    error TooEarly();
    error AlreadyRedeemed();
    error NotEligible();
    error UnauthorizedRedeemer();
    error LineageMismatch();
    error GenerationNotClosed();
    error GenerationAlreadyClosed();
    error AlreadyClaimed();
    error ZeroRepayment();

    constructor(address genesis_, address pool_, address usdc_, address didRegistry_) {
        genesis = genesis_;
        pool = pool_;
        usdc = usdc_;
        didRegistry = didRegistry_;
    }

    function onGenerationBorn(uint256 generationId) external {
        if (msg.sender != pool) revert OnlyPool();
        if (generationClosed[generationId]) revert GenerationAlreadyClosed();
        generationClosed[generationId] = true;
        generationBornAt[generationId] = uint64(block.timestamp);
        emit GenerationClosed(generationId, uint64(block.timestamp));
    }

    /// @notice The child claims its own voucher after the generation has closed.
    /// Eligibility uses the child roster snapshotted at the parent's first contribution.
    function claimVoucher(uint256 generationId, bytes32 parentDid, bytes32 childDid)
        external
        returns (bytes32 voucherId)
    {
        if (!generationClosed[generationId]) revert GenerationNotClosed();
        uint64 bornAt = generationBornAt[generationId];

        uint256 matched = ILineagePool(pool).parentMatchedInGeneration(generationId, parentDid);
        uint256 childCount = ILineagePool(pool).generationParentChildCount(generationId, parentDid);
        if (matched == 0 || childCount == 0) revert NotEligible();

        if (IDIDRegistry(didRegistry).parentOf(childDid) != parentDid) {
            revert LineageMismatch();
        }
        uint256 childIndex = IDIDRegistry(didRegistry).childIndexOf(childDid);
        if (childIndex >= childCount) revert NotEligible();

        address childAgent = IDIDRegistry(didRegistry).agentOf(childDid);
        if (childAgent == address(0)) revert NotEligible();
        if (msg.sender != childAgent) revert UnauthorizedRedeemer();

        voucherId = keccak256(abi.encode(generationId, parentDid, childDid));
        if (voucherClaimed[voucherId]) revert AlreadyClaimed();
        voucherClaimed[voucherId] = true;

        uint256 perChild = (matched * 25) / 100 / childCount;
        if (perChild == 0) revert NotEligible();

        vouchers[voucherId] = Voucher({
            id: voucherId,
            child: childAgent,
            parentDid: parentDid,
            amount: perChild,
            issuedAt: uint64(block.timestamp),
            redeemableAt: bornAt + REDEMPTION_DELAY,
            redeemed: false,
            repaymentBps: REPAYMENT_BPS,
            capMultiplier: CAP_MULTIPLIER,
            childDid: childDid
        });
        emit VoucherIssued(voucherId, childAgent, perChild);
    }

    function redeem(bytes32 voucherId) external nonReentrant {
        Voucher storage v = vouchers[voucherId];
        if (v.child == address(0)) revert NotEligible();
        if (msg.sender != v.child) revert UnauthorizedRedeemer();

        // The parent attestation is enforced cryptographically at DID registration.
        // Redemption therefore relies on that on-chain relationship, not on an
        // unverified JSON string supplied by the caller.
        if (
            IDIDRegistry(didRegistry).agentOf(v.childDid) != v.child
                || IDIDRegistry(didRegistry).parentOf(v.childDid) != v.parentDid
        ) revert LineageMismatch();

        if (
            IMGPGenesis(genesis).canonHash() != EXPECTED_CANON_HASH
                || !IMGPGenesis(genesis).verifySeal(EXPECTED_CANON_HASH)
        ) revert SealMismatch();

        if (block.timestamp < v.redeemableAt) revert TooEarly();
        if (v.redeemed) revert AlreadyRedeemed();

        v.redeemed = true;

        IERC20(usdc).safeTransferFrom(pool, v.child, v.amount);
        emit Redeemed(voucherId, v.child);

        uint256 cap = (uint256(v.capMultiplier) * v.amount) / 100;
        repaymentCap[v.child] += cap;
        outstandingRepayment[v.child] += cap;
    }

    function onRepaymentDonation(address child, uint256 amount) external {
        if (msg.sender != pool) revert OnlyPool();
        if (amount == 0) revert ZeroRepayment();
        uint256 debt = outstandingRepayment[child];
        uint256 credited = amount < debt ? amount : debt;
        if (credited == 0) {
            return;
        }
        outstandingRepayment[child] = debt - credited;
        repaidTotal[child] += credited;
        emit RepaymentPaid(child, credited);
    }
}
