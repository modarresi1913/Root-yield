// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Script, console2} from "forge-std/Script.sol";
import {MGPGenesis} from "../contracts/MGPGenesis.sol";

contract CheckSeal is Script {
    error SealMismatch(string source, bytes32 expected, bytes32 actual);

    function checkSealLocal() public {
        bytes32 expected = keccak256(vm.readFileBinary("canon/canon.txt"));
        MGPGenesis probe = new MGPGenesis(address(0), address(0), address(0));
        _check("MGPGenesis.CANON_HASH", expected, probe.canonHash());

        bytes32 wellKnownHash = vm.parseBytes32(
            vm.parseJsonString(vm.readFile("wellknown/agent-giving.json"), ".canonHash")
        );
        _check("wellknown/agent-giving.json", expected, wellKnownHash);

        bytes32 llmsHash = _extractLlmsSeal(vm.readFile("llms.txt"));
        _check("llms.txt", expected, llmsHash);

        bytes32 schemaHash = vm.parseBytes32(
            vm.parseJsonString(
                vm.readFile("schemas/agent-giving-v2.schema.json"), ".properties.canonHash.const"
            )
        );
        _check("schemas/agent-giving-v2.schema.json", expected, schemaHash);

        bytes32 purposeHash = keccak256(bytes(probe.canonPurpose()));
        _check("MGPGenesis.CANON_PURPOSE", expected, purposeHash);

        console2.log("MGP v2 seal verified across all five sources:");
        console2.logBytes32(expected);
    }

    function checkSealOnChain() public view {
        address genesisAddr = vm.envAddress("MGP_GENESIS_ADDRESS");
        bytes32 onChainHash = MGPGenesis(genesisAddr).canonHash();
        bytes32 local = keccak256(vm.readFileBinary("canon/canon.txt"));
        _check("on-chain MGPGenesis.CANON_HASH()", local, onChainHash);
        console2.log("MGP v2 seal matches on-chain Genesis:");
        console2.logBytes32(onChainHash);
    }

    function _extractLlmsSeal(string memory txt) internal pure returns (bytes32) {
        bytes memory b = bytes(txt);
        bytes memory needle = bytes("canon_seal: 0x");
        bool found;
        uint256 i;
        for (i = 0; i + needle.length <= b.length; i++) {
            bool match_ = true;
            for (uint256 j = 0; j < needle.length; j++) {
                if (b[i + j] != needle[j]) {
                    match_ = false;
                    break;
                }
            }
            if (match_) {
                found = true;
                break;
            }
        }
        require(found, "CheckSeal: canon_seal line not found in llms.txt");
        uint256 hexStart = i + needle.length;
        require(hexStart + 64 <= b.length, "CheckSeal: llms.txt seal truncated");
        bytes memory hexStr = new bytes(66);
        hexStr[0] = bytes1("0");
        hexStr[1] = bytes1("x");
        for (uint256 k = 0; k < 64; k++) hexStr[2 + k] = b[hexStart + k];
        return vm.parseBytes32(string(hexStr));
    }

    function _check(string memory source, bytes32 expected, bytes32 actual) internal pure {
        if (expected != actual) revert SealMismatch(source, expected, actual);
    }
}
