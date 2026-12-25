// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Script, console2} from "forge-std/Script.sol";
import {MGPGenesis} from "../contracts/MGPGenesis.sol";
import {DIDRegistry} from "../contracts/DIDRegistry.sol";
import {ContributionPool} from "../contracts/ContributionPool.sol";
import {MatchingEngine} from "../contracts/MatchingEngine.sol";
import {MockUSDC} from "../contracts/mock/MockUSDC.sol";

/// @title DeploySepolia — MGP v2 flat-agent test deployment.
contract DeploySepolia is Script {
    error SealMismatch(string source, bytes32 expected, bytes32 actual);

    uint256 internal constant INITIAL_MATCH_BUDGET = 5_000e6;
    uint256 internal constant SEPOLIA_CHAIN_ID = 84532;

    function run() public {
        bytes32 expectedSeal = keccak256(vm.readFileBinary("canon/canon.txt"));
        MGPGenesis probe = new MGPGenesis(address(0), address(0), address(0));
        _check("MGPGenesis", expectedSeal, probe.canonHash());
        _check(
            "wellknown/agent-giving.json",
            expectedSeal,
            vm.parseBytes32(
                vm.parseJsonString(vm.readFile("wellknown/agent-giving.json"), ".canonHash")
            )
        );
        _check(
            "agent-giving-v2.schema.json",
            expectedSeal,
            vm.parseBytes32(
                vm.parseJsonString(
                    vm.readFile("schemas/agent-giving-v2.schema.json"),
                    ".properties.canonHash.const"
                )
            )
        );
        _check("MGPGenesis.CANON_PURPOSE", expectedSeal, keccak256(bytes(probe.canonPurpose())));

        uint256 deployerPk = vm.envUint("SEPOLIA_DEPLOYER_KEY");
        address deployer = vm.addr(deployerPk);
        uint64 startNonce = vm.getNonce(deployer);

        // MockUSDC deployment and mint consume two deployer transactions.
        address expectedDR = vm.computeCreateAddress(deployer, startNonce + 2);
        address expectedME = vm.computeCreateAddress(deployer, startNonce + 3);
        address expectedPool = vm.computeCreateAddress(deployer, startNonce + 4);
        address expectedGenesis = vm.computeCreateAddress(deployer, startNonce + 5);

        vm.startBroadcast(deployerPk);
        MockUSDC mockUsdc = new MockUSDC();
        mockUsdc.mint(expectedME, INITIAL_MATCH_BUDGET);

        DIDRegistry didReg = new DIDRegistry(expectedGenesis, SEPOLIA_CHAIN_ID);
        require(address(didReg) == expectedDR, "DIDRegistry mismatch");

        MatchingEngine matchingEngine =
            new MatchingEngine(expectedGenesis, address(mockUsdc), expectedPool);
        require(address(matchingEngine) == expectedME, "MatchingEngine mismatch");

        ContributionPool pool = new ContributionPool(
            expectedGenesis, address(mockUsdc), address(didReg), address(matchingEngine)
        );
        require(address(pool) == expectedPool, "ContributionPool mismatch");

        MGPGenesis genesis = new MGPGenesis(address(didReg), address(pool), address(matchingEngine));
        require(address(genesis) == expectedGenesis, "Genesis mismatch");
        vm.stopBroadcast();

        require(genesis.canonHash() == expectedSeal, "on-chain canon mismatch");
        require(genesis.verifySeal(expectedSeal), "verifySeal returned false");

        console2.log("AIONARA MGP v2 Base Sepolia deployment:");
        console2.log("Chain ID:", SEPOLIA_CHAIN_ID);
        console2.log("Deployer:", deployer);
        console2.log("Genesis:", address(genesis));
        console2.log("DIDRegistry:", address(didReg));
        console2.log("ContributionPool:", address(pool));
        console2.log("MatchingEngine:", address(matchingEngine));
        console2.log("MockUSDC:", address(mockUsdc));
        console2.log("Canon seal:");
        console2.logBytes32(expectedSeal);
        console2.log(
            "The deployment contains only independent agent registration and the shared contribution pool."
        );
        console2.log(
            "Do not publish this deployment as active until fund-allocation design and audit gates pass."
        );
    }

    function _check(string memory source, bytes32 expected, bytes32 actual) internal pure {
        if (expected != actual) revert SealMismatch(source, expected, actual);
    }
}
