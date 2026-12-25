// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface ILineagePool {
    function poolBalance() external view returns (uint256);
    function contributions(uint256 contributionId)
        external
        view
        returns (bytes32 parentDid, uint256 matchedAmount, uint64 contributedAt, uint32 eligibleChildCount);
    function contributionCount() external view returns (uint256);
    function usdc() external view returns (address);
    function voucherRedeem() external view returns (address);
}
