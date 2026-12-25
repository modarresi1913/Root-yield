// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface IContributionPool {
    function poolBalance() external view returns (uint256);
    function contributionCount() external view returns (uint256);
    function usdc() external view returns (address);
    function contributions(uint256 contributionId)
        external
        view
        returns (
            bytes32 donorDid,
            uint256 donatedAmount,
            uint256 matchedAmount,
            uint64 contributedAt
        );
}
