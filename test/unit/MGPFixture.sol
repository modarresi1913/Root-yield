// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Test} from "forge-std/Test.sol";
import {MGPGenesis} from "../../contracts/MGPGenesis.sol";
import {DIDRegistry} from "../../contracts/DIDRegistry.sol";
import {ContributionPool} from "../../contracts/ContributionPool.sol";
import {MatchingEngine} from "../../contracts/MatchingEngine.sol";
import {MockUSDC} from "../../contracts/mock/MockUSDC.sol";
import {MessageHashUtils} from "@openzeppelin/contracts/utils/cryptography/MessageHashUtils.sol";

abstract contract MGPFixture is Test {
    MockUSDC public usdc;
    MGPGenesis public genesis;
    DIDRegistry public didReg;
    ContributionPool public pool;
    MatchingEngine public me;

    uint256 internal constant INITIAL_MATCH_BUDGET = 5_000e6;
    uint256 internal constant AGENT_A_PK = 0xA11CE;
    uint256 internal constant AGENT_B_PK = 0xB0B;
    uint256 internal constant DONOR_PK = 0xD0D;
    uint256 internal constant ATTACKER_PK = 0xE171;

    address internal agentA;
    address internal agentB;
    address internal donorAddr;
    address internal attackerAddr;

    bytes32 internal constant AGENT_A_DID = bytes32(uint256(0xCAFE_BABE_001));
    bytes32 internal constant AGENT_B_DID = bytes32(uint256(0xCAFE_BABE_002));
    bytes32 internal constant DONOR_DID = bytes32(uint256(0xCAFE_BABE_003));

    function setUp() public virtual {
        agentA = vm.addr(AGENT_A_PK);
        agentB = vm.addr(AGENT_B_PK);
        donorAddr = vm.addr(DONOR_PK);
        attackerAddr = vm.addr(ATTACKER_PK);

        uint64 startNonce = vm.getNonce(address(this));
        address expectedDR = vm.computeCreateAddress(address(this), startNonce + 1);
        address expectedME = vm.computeCreateAddress(address(this), startNonce + 2);
        address expectedPool = vm.computeCreateAddress(address(this), startNonce + 3);
        address expectedGenesis = vm.computeCreateAddress(address(this), startNonce + 4);

        usdc = new MockUSDC();
        deal(address(usdc), expectedME, INITIAL_MATCH_BUDGET);
        didReg = new DIDRegistry(expectedGenesis, block.chainid);
        require(address(didReg) == expectedDR, "DID registry address mismatch");
        me = new MatchingEngine(expectedGenesis, address(usdc), expectedPool);
        require(address(me) == expectedME, "matching engine address mismatch");
        pool = new ContributionPool(expectedGenesis, address(usdc), address(didReg), address(me));
        require(address(pool) == expectedPool, "contribution pool address mismatch");
        genesis = new MGPGenesis(address(didReg), address(pool), address(me));
        require(address(genesis) == expectedGenesis, "genesis address mismatch");

        deal(address(usdc), agentA, 100_000e6);
        deal(address(usdc), agentB, 100_000e6);
        deal(address(usdc), donorAddr, 100_000e6);
        deal(address(usdc), attackerAddr, 100_000e6);
    }

    function _signAgentRegistration(
        bytes32 did,
        address agent,
        address genesisAddr,
        uint256 chainId,
        uint256 pk
    ) internal pure returns (bytes memory) {
        bytes32 payloadHash = keccak256(abi.encode(did, agent, genesisAddr, chainId));
        bytes32 ethHash = MessageHashUtils.toEthSignedMessageHash(payloadHash);
        (uint8 v, bytes32 r, bytes32 s) = vm.sign(pk, ethHash);
        return abi.encodePacked(r, s, v);
    }

    function _registerAgent(bytes32 did, address agent, uint256 pk)
        internal
        returns (bytes32)
    {
        bytes memory sig =
            _signAgentRegistration(did, agent, address(genesis), block.chainid, pk);
        vm.prank(agent);
        didReg.register(did, agent, sig);
        return did;
    }

    function _receiveWithAuthorizationHash(
        address token,
        address from,
        address to,
        uint256 value,
        uint256 validAfter,
        uint256 validBefore,
        bytes32 nonce
    ) internal view returns (bytes32) {
        bytes32 typehash = keccak256(
            "ReceiveWithAuthorization(address from,address to,uint256 value,uint256 validAfter,uint256 validBefore,bytes32 nonce)"
        );
        bytes32 domainSep = MockUSDC(token).domainSeparator();
        bytes32 structHash =
            keccak256(abi.encode(typehash, from, to, value, validAfter, validBefore, nonce));
        return keccak256(abi.encodePacked("\x19\x01", domainSep, structHash));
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
        bytes32 hash = _receiveWithAuthorizationHash(
            token, from, to, value, validAfter, validBefore, nonce
        );
        (uint8 v, bytes32 r, bytes32 s) = vm.sign(pk, hash);
        return abi.encodePacked(r, s, v);
    }
}
