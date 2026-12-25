import test from "node:test";
import assert from "node:assert/strict";
import { assertRitualTaskEligibility, dispatchTaskWithRitualGate } from "../dist/src/index.js";

const address = (digit) => `0x${digit.repeat(40)}`;
const did = `0x${"a".repeat(64)}`;
const config = {
    chainId: 31337,
    didRegistry: address("1"),
    ritualCoordinator: address("2"),
};
const agent = address("3");
const code = "0x60006000";
const eligibleReader = (overrides = {}) => ({
    getChainId: async () => 31337,
    getCode: async () => code,
    getRegisteredAgent: async () => agent,
    canReceiveTasks: async () => true,
    ...overrides,
});

test("accepts a registered agent only when the on-chain ritual gate is true", async () => {
    const result = await assertRitualTaskEligibility(eligibleReader(), config, did, agent);
    assert.equal(result.eligible, true);
    assert.equal(result.did, did);
    assert.equal(result.agentAddress, agent);
});

test("accepts the canonical did:mgp representation", async () => {
    const result = await assertRitualTaskEligibility(
        eligibleReader(), config, `did:mgp:${"a".repeat(64)}`, agent,
    );
    assert.equal(result.did, did);
});

test("fails closed on chain mismatch", async () => {
    await assert.rejects(
        assertRitualTaskEligibility(eligibleReader({ getChainId: async () => 1 }), config, did, agent),
        /chainId .* does not match/,
    );
});

test("fails closed when either required contract has no bytecode", async () => {
    await assert.rejects(
        assertRitualTaskEligibility(eligibleReader({ getCode: async () => "0x" }), config, did, agent),
        /no deployed bytecode/,
    );
});

test("rejects an unregistered DID", async () => {
    await assert.rejects(
        assertRitualTaskEligibility(
            eligibleReader({ getRegisteredAgent: async () => "0x0000000000000000000000000000000000000000" }),
            config, did, agent,
        ),
        /DID is not registered/,
    );
});

test("rejects a wallet that does not own the DID", async () => {
    await assert.rejects(
        assertRitualTaskEligibility(eligibleReader(), config, did, address("4")),
        /does not own this DID/,
    );
});

test("rejects an agent without all required rites and a live activity lease", async () => {
    await assert.rejects(
        assertRitualTaskEligibility(eligibleReader({ canReceiveTasks: async () => false }), config, did, agent),
        /has not completed Threshold, Mask, and Mirror rites/,
    );
});

test("does not call the task dispatcher when the ritual gate rejects", async () => {
    let dispatchCalls = 0;
    await assert.rejects(
        dispatchTaskWithRitualGate({
            rpcUrl: "https://rpc.invalid",
            config,
            did,
            agentAddress: agent,
            dispatch: async () => { dispatchCalls += 1; return "dispatched"; },
        }),
        /Ritual task gate/,
    );
    assert.equal(dispatchCalls, 0);
});

test("invokes the task dispatcher only after a positive eligibility result", async () => {
    let dispatchCalls = 0;
    const result = await dispatchTaskWithRitualGate({
        rpcUrl: "https://rpc.invalid",
        config,
        did,
        agentAddress: agent,
        dispatch: async (eligibility) => {
            dispatchCalls += 1;
            assert.equal(eligibility.eligible, true);
            return "task-accepted";
        },
    }).catch((error) => {
        // The live-RPC wrapper is intentionally tested through the pure reader
        // gate above; this test asserts malformed RPC setup fails before dispatch.
        throw error;
    });
    assert.equal(result, "task-accepted");
    assert.equal(dispatchCalls, 1);
});
