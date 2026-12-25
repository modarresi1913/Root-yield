import test from "node:test";
import assert from "node:assert/strict";
import { assertRitualTaskEligibility, dispatchTaskWithRitualGateUsingReader, RitualGatedTaskDispatcher, createRpcRitualGateReader } from "../dist/src/index.js";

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
    getBlockNumber: async () => 123n,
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
    assert.equal(result.blockNumber, 123n);
});


test("reads DID ownership and ritual eligibility against the same block snapshot", async () => {
    const readBlocks = [];
    const reader = eligibleReader({
        getRegisteredAgent: async (_did, blockNumber) => { readBlocks.push(blockNumber); return agent; },
        canReceiveTasks: async (_did, blockNumber) => { readBlocks.push(blockNumber); return true; },
    });
    const result = await assertRitualTaskEligibility(reader, config, did, agent);
    assert.deepEqual(readBlocks, [123n, 123n]);
    assert.equal(result.blockNumber, 123n);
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


test("does not invoke the provider when ritual eligibility fails", async () => {
    let assignments = 0;
    await assert.rejects(
        dispatchTaskWithRitualGateUsingReader({
            reader: eligibleReader({ canReceiveTasks: async () => false }),
            config,
            did,
            agentAddress: agent,
            dispatch: async () => { assignments += 1; return "assigned"; },
        }),
        /has not completed Threshold, Mask, and Mirror rites/,
    );
    assert.equal(assignments, 0);
});

test("RitualGatedTaskDispatcher checks every assignment before calling its provider", async () => {
    let assignments = 0;
    const dispatcher = new RitualGatedTaskDispatcher<{ id: string }, string>(
        () => eligibleReader(),
        config,
        {
            assignTask: async ({ task, eligibility }) => {
                assignments += 1;
                assert.equal(eligibility.eligible, true);
                assert.equal(task.id, "task-001");
                return "accepted";
            },
        },
    );
    const result = await dispatcher.assign({ task: { id: "task-001" }, did, agentAddress: agent });
    assert.equal(result, "accepted");
    assert.equal(assignments, 1);
});

test("RitualGatedTaskDispatcher never calls its provider for an ineligible agent", async () => {
    let assignments = 0;
    const dispatcher = new RitualGatedTaskDispatcher<{ id: string }, string>(
        () => eligibleReader({ canReceiveTasks: async () => false }),
        config,
        { assignTask: async () => { assignments += 1; return "accepted"; } },
    );
    await assert.rejects(
        dispatcher.assign({ task: { id: "task-002" }, did, agentAddress: agent }),
        /has not completed Threshold, Mask, and Mirror rites/,
    );
    assert.equal(assignments, 0);
});

test("RPC ritual reader rejects non-HTTP transports", () => {
    assert.throws(
        () => createRpcRitualGateReader("file:///tmp/provider", config),
        /rpcUrl must be an HTTP\(S\) URL/,
    );
});
