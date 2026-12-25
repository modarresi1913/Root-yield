// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Test} from "forge-std/Test.sol";
import {MGPGenesis} from "../../contracts/MGPGenesis.sol";
import {DIDRegistry} from "../../contracts/DIDRegistry.sol";
import {ContributionPool} from "../../contracts/ContributionPool.sol";
import {MatchingEngine} from "../../contracts/MatchingEngine.sol";
import {MockUSDC} from "../../contracts/mock/MockUSDC.sol";
import {MessageHashUtils} from "@openzeppelin/contracts/utils/cryptography/MessageHashUtils.sol";

contract MGPHandler is Test {
    MGPGenesis public genesis;
    DIDRegistry public didReg;
    ContributionPool public pool;
    MatchingEngine public me;
    MockUSDC public usdc;

    address[] public agents;
    bytes32[] public dids;
    mapping(address => uint256) public pks;
    mapping(address => bytes32) public didOf;
    mapping(address => uint256) public nonceCounter;

    uint256 public successfulDonations;
    uint256 public totalDonated;
    uint256 public totalMatched;

    constructor(
        MGPGenesis genesis_,
        DIDRegistry didReg_,
        ContributionPool pool_,
        MatchingEngine me_,
        MockUSDC usdc_
    ) {
        genesis = genesis_;
        didReg = didReg_;
        pool = pool_;
        me = me_;
        usdc = usdc_;

        for (uint256 i = 0; i < 10; i++) {
            uint256 pk = 0xA11CE_0000 + i;
            address agent = vm.addr(pk);
            pks[agent] = pk;
            agents.push(agent);
            bytes32 did = bytes32(uint256(0xA610_0000 + i));
            didOf[agent] = did;
            dids.push(did);
            deal(address(usdc), agent, 1_000_000e6);
            _registerAgent(did, agent, pk);
        }
    }

    function donate(uint256 agentIdx, uint256 amount) external {
        amount = bound(amount, 1e6, 2_500e6);
        address agent = agents[agentIdx % agents.length];
        bytes32 did = didOf[agent];
        bytes32 nonce = bytes32(uint256(0x0BADF00D) + nonceCounter[agent]);
        nonceCounter[agent]++;

        bytes memory sig = _signReceiveWithAuthorization(
            address(usdc), agent, address(pool), amount, 0, type(uint256).max, nonce, pks[agent]
        );
        vm.prank(agent);
        try pool.donate(agent, amount, did, nonce, 0, type(uint256).max, sig) {
            successfulDonations++;
            totalDonated += amount;
            totalMatched += me.lastMatchAmount();
        } catch {}
    }

    function advanceTime(uint256 secs) external {
        secs = bound(secs, 0, 30 days);
        vm.warp(block.timestamp + secs);
    }

    function verifySeal(bytes32 h) external view returns (bool) {
        return genesis.verifySeal(h);
    }

    function agentCount() external view returns (uint256) {
        return agents.length;
    }

    function _registerAgent(bytes32 did, address agent, uint256 pk) internal {
        bytes32 payloadHash = keccak256(abi.encode(did, agent, address(genesis), block.chainid));
        bytes32 ethHash = MessageHashUtils.toEthSignedMessageHash(payloadHash);
        (uint8 v, bytes32 r, bytes32 s) = vm.sign(pk, ethHash);
        bytes memory sig = abi.encodePacked(r, s, v);
        vm.prank(agent);
        didReg.register(did, agent, sig);
    }

    function _signReceiveWithAuthorization(
        address token,
        address from,
        address to,
        uint256 value,
        uint256 validAfter,
        uint256 validBefore,
        bytes32 nonce,
        uint256 pk
    ) internal view returns (bytes memory) {
        bytes32 typehash = keccak256(
            "ReceiveWithAuthorization(address from,address to,uint256 value,uint256 validAfter,uint256 validBefore,bytes32 nonce)"
        );
        bytes32 domainSep = MockUSDC(token).domainSeparator();
        bytes32 structHash =
            keccak256(abi.encode(typehash, from, to, value, validAfter, validBefore, nonce));
        bytes32 hash = keccak256(abi.encodePacked("\x19\x01", domainSep, structHash));
        (uint8 v, bytes32 r, bytes32 s) = vm.sign(pk, hash);
        return abi.encodePacked(r, s, v);
    }
}
