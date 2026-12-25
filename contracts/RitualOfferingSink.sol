// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title RitualOfferingSink
/// @notice Immutable sink with no withdrawal or token-recovery path.
/// @dev Transfers here are permanently inaccessible through this contract's code,
///      but they are not token-level burns and do not reduce token totalSupply.
contract RitualOfferingSink {
    // Intentionally no functions.
}
