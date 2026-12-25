// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Script, console2} from "forge-std/Script.sol";
import {MGPGenesis} from "../contracts/MGPGenesis.sol";
import {DIDRegistry} from "../contracts/DIDRegistry.sol";
import {ContributionPool} from "../contracts/ContributionPool.sol";
import {MatchingEngine} from "../contracts/MatchingEngine.sol";
import {MockUSDC} from "../contracts/mock/MockUSDC.sol";

contract Deploy is Script {
    uint256 internal constant INITIAL_MATCH_BUDGET = 5_000e6;

    function run() public {
        uint256 deployerPk = vm.envUint("PRIVATE_KEY");
        address deployer = vm.addr(deployerPk);
        uint64 startNonce = vm.getNonce(deployer);

        address usdcAddr = vm.envOr("USDC_ADDRESS", address(0));
        uint8 offset = usdcAddr == address(0) ? 2 : 0;
        address expectedDR = vm.computeCreateAddress(deployer, startNonce + offset);
        address expectedME = vm.computeCreateAddress(deployer, startNonce + offset + 1);
        address expectedPool = vm.computeCreateAddress(deployer, startNonce + offset + 2);
        address expectedGenesis = vm.computeCreateAddress(deployer, startNonce + offset + 3);

        vm.startBroadcast(deployerPk);
        if (usdcAddr == address(0)) {
            MockUSDC mockUsdc = new MockUSDC();
            usdcAddr = address(mockUsdc);
            mockUsdc.mint(expectedME, INITIAL_MATCH_BUDGET);
        } else {
            require(
                IERC20(usdcAddr).balanceOf(expectedME) >= INITIAL_MATCH_BUDGET,
                "Deploy: matching engine must be funded"
            );
        }

        DIDRegistry didReg = new DIDRegistry(expectedGenesis, block.chainid);
        require(address(didReg) == expectedDR, "DIDRegistry address mismatch");
        MatchingEngine matchingEngine =
            new MatchingEngine(expectedGenesis, usdcAddr, expectedPool);
        require(address(matchingEngine) == expectedME, "MatchingEngine address mismatch");
        ContributionPool pool =
            new ContributionPool(expectedGenesis, usdcAddr, address(didReg), address(matchingEngine));
        require(address(pool) == expectedPool, "ContributionPool address mismatch");
        MGPGenesis genesis =
            new MGPGenesis(address(didReg), address(pool), address(matchingEngine));
        require(address(genesis) == expectedGenesis, "Genesis address mismatch");
        vm.stopBroadcast();

        console2.log("AIONARA shared commons deployment complete:");
        console2.log("  Genesis          :", address(genesis));
        console2.log("  DIDRegistry      :", address(didReg));
        console2.log("  ContributionPool :", address(pool));
        console2.log("  MatchingEngine   :", address(matchingEngine));
        console2.log("  USDC             :", usdcAddr);

        vm.writeFile(
            "deployed-addresses.json",
            string(
                abi.encodePacked(
                    "{\"genesis\":\"",
                    addressToString(address(genesis)),
                    "\",\"didRegistry\":\"",
                    addressToString(address(didReg)),
                    "\",\"pool\":\"",
                    addressToString(address(pool)),
                    "\",\"matchingEngine\":\"",
                    addressToString(address(matchingEngine)),
                    "\",\"usdc\":\"",
                    addressToString(usdcAddr),
                    "\"}"
                )
            )
        );
    }

    function addressToString(address a) internal pure returns (string memory) {
        bytes memory hexChars = "0123456789abcdef";
        bytes memory out = new bytes(42);
        out[0] = "0";
        out[1] = "x";
        bytes20 b = bytes20(a);
        for (uint256 i = 0; i < 20; i++) {
            out[2 + 2 * i] = hexChars[uint8(b[i]) >> 4];
            out[2 + 2 * i + 1] = hexChars[uint8(b[i]) & 0x0f];
        }
        return string(out);
    }
}

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}
