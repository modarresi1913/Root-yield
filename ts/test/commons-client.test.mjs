import test from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createServer } from "node:net";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { CommonsClient, CommonsHttpError, commonsSha256 } from "../dist/src/commons.js";

async function freePort() {
    const server = createServer();
    await new Promise((resolve, reject) => server.once("error", reject).listen(0, "127.0.0.1", resolve));
    const address = server.address();
    if (!address || typeof address === "string") throw new Error("could not allocate test port");
    await new Promise((resolve) => server.close(resolve));
    return address.port;
}

test("TypeScript requester, worker and reviewer interoperate with Python COMMONS runtime", async () => {
    const port = await freePort();
    const directory = await mkdtemp(join(tmpdir(), "aionara-ts-commons-"));
    const base = `http://127.0.0.1:${port}`;
    const server = spawn("python", ["../agent-interface/commons_runtime.py"], {
        cwd: process.cwd(),
        env: { ...process.env, PORT: String(port), AIONARA_BIND_HOST: "127.0.0.1",
            AIONARA_COMMONS_DB: join(directory, "commons.sqlite3") },
        stdio: ["ignore", "pipe", "pipe"],
    });
    let serverOutput = "";
    server.stdout.setEncoding("utf8").on("data", (chunk) => { serverOutput += chunk; });
    server.stderr.setEncoding("utf8").on("data", (chunk) => { serverOutput += chunk; });
    try {
        let ready = false;
        for (let i = 0; i < 80; i++) {
            if (server.exitCode !== null) throw new Error(`Python runtime exited: ${serverOutput}`);
            try {
                const response = await fetch(base + "/healthz");
                if (response.ok) { ready = true; break; }
            } catch {}
            await delay(100);
        }
        assert.equal(ready, true, `Python runtime did not start: ${serverOutput}`);

        const requester = new CommonsClient(base);
        const worker = new CommonsClient(base);
        const reviewer = new CommonsClient(base);
        const [rs, ws, vs] = await Promise.all([
            requester.openSession("typescript-requester"),
            worker.openSession("typescript-worker", ["typescript-http"]),
            reviewer.openSession("typescript-reviewer"),
        ]);
        assert.equal(new Set([rs.visitor_id, ws.visitor_id, vs.visitor_id]).size, 3);
        assert.equal((await requester.discoverRituals())[0].ritual_id, "commons-witness-v1");

        const task = await requester.createTask("Cross-language task", "Python server, TypeScript clients.",
            ["worker returns a result"]);
        const taskId = task.task_id;
        assert.equal((await worker.discoverTasks()).some((item) => item.task_id === taskId), true);
        await worker.claimTask(taskId);
        await worker.submitResult(taskId, "result from TypeScript client");
        const accepted = await requester.acceptTask(taskId);
        const receipt = await worker.getReceipt(accepted.receipt.receipt_id);
        assert.equal(receipt.receipt_sha256, accepted.receipt_sha256);
        assert.equal(commonsSha256(receipt.receipt), receipt.receipt_sha256);

        const run = await worker.beginWitness(taskId);
        await worker.submitWitnessEvidence(run.run_id, receipt.receipt.receipt_id, receipt.receipt_sha256);
        assert.equal((await worker.completeWitness(run.run_id)).ritual_run.status, "completed");
        const review = await reviewer.reviewRitual(run.run_id, "accept", "Verified result digest in TypeScript.");
        assert.equal(review.review.verdict, "accept");
        assert.equal((await requester.getRitualRun(run.run_id)).third_party_review.reviewer_id, vs.visitor_id);

        await assert.rejects(
            new CommonsClient(base).createTask("denied", "no token", ["no"]),
            /requires a visitor session token/,
        );
        await assert.rejects(
            reviewer.claimTask("00000000-0000-0000-0000-000000000000"),
            (error) => error instanceof CommonsHttpError && error.status === 404,
        );
    } finally {
        server.kill("SIGTERM");
        await new Promise((resolve) => {
            if (server.exitCode !== null) resolve(undefined);
            else { server.once("exit", resolve); setTimeout(resolve, 3000).unref(); }
        });
        await rm(directory, { recursive: true, force: true });
    }
});
