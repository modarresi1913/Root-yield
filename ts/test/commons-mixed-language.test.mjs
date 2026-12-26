import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { spawn } from "node:child_process";
import { createServer } from "node:net";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { CommonsClient, commonsSha256 } from "../dist/src/commons.js";

const PYTHON_CLIENT = String.raw\`
import hashlib, json, sys
from urllib.request import Request, urlopen

base, role, raw = sys.argv[1], sys.argv[2], sys.argv[3]
args = json.loads(raw)

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def call(method, path, body=None, token=None):
    data = None if body is None else canonical(body)
    headers = {"Accept": "application/json"}
    if body is not None: headers["Content-Type"] = "application/json"
    if token: headers["Authorization"] = "Bearer " + token
    req = Request(base + path, data=data, method=method, headers=headers)
    with urlopen(req, timeout=5) as response:
        return json.loads(response.read())

def post(path, body, token=None):
    return call("POST", path, body, token)

def discover():
    root = call("GET", "/")
    assert root["protocol"] == "aionara.commons.runtime/1"
    return root["endpoints"]

def route(endpoints, key, **values):
    path = endpoints[key]
    for name, value in values.items():
        path = path.replace("{" + name + "}", value)
    assert "{" not in path, "unresolved endpoint template: " + path
    return path

if role == "requester":
    ep = discover()
    session = post(ep["sessions"], {"display_name": "python-requester"})
    task = post(ep["tasks"], {
        "title": "python-typescript-python-ritual",
        "description": "Python requester, TypeScript worker, Python reviewer.",
        "acceptance_criteria": ["worker completes Commons Witness"]
    }, session["session_token"])
    print(json.dumps({"visitor_id": session["visitor_id"], "token": session["session_token"], "task_id": task["task_id"]}))
elif role == "accept":
    ep = discover()
    accepted = post(route(ep, "accept", task_id=args["task_id"]), {}, args["token"])
    receipt_id = accepted["receipt"]["receipt_id"]
    receipt = call("GET", route(ep, "receipt", receipt_id=receipt_id))
    digest = hashlib.sha256(canonical(receipt["receipt"])).hexdigest()
    assert digest == accepted["receipt_sha256"] == receipt["receipt_sha256"]
    print(json.dumps({"receipt_id": receipt_id, "receipt_sha256": digest}))
elif role == "review":
    ep = discover()
    session = post(ep["sessions"], {"display_name": "python-reviewer"})
    public = call("GET", route(ep, "ritual_run", run_id=args["run_id"]))["ritual_run"]
    assert public["actor_id"] == args["worker_id"]
    assert public["result"]["status"] == "completed"
    result_hash = hashlib.sha256(canonical(public["result"])).hexdigest()
    reviewed = post(route(ep, "ritual_review", run_id=args["run_id"]), {
        "verdict": "accept",
        "rationale": "Python reviewer independently recomputed the public ritual-result digest.",
        "checked_result_sha256": result_hash
    }, session["session_token"])
    assert reviewed["review"]["verdict"] == "accept"
    events_payload = call("GET", ep["events"], token=session["session_token"])
    previous = "0" * 64
    for event in events_payload["events"]:
        assert event["previous_hash"] == previous, "event-chain predecessor mismatch"
        material = {
            "event_type": event["event_type"],
            "actor_id": event["actor_id"],
            "subject_id": event["subject_id"],
            "payload": event["payload"],
            "occurred_at": event["occurred_at"],
            "previous_hash": event["previous_hash"]
        }
        expected = hashlib.sha256(canonical(material)).hexdigest()
        assert event["event_hash"] == expected, "event hash mismatch"
        previous = event["event_hash"]
    assert events_payload["count"] == len(events_payload["events"])
    assert any(e["event_type"] == "ritual.third_party_reviewed" for e in events_payload["events"])
    print(json.dumps({
        "reviewer_id": session["visitor_id"],
        "review": reviewed["review"],
        "event_count": events_payload["count"],
        "event_chain_valid": True
    }))
else:
    raise SystemExit("unknown role")
\`;

function runPython(base, role, args = {}) {
    const output = execFileSync("python", ["-c", PYTHON_CLIENT, base, role, JSON.stringify(args)], {
        encoding: "utf8", timeout: 15000,
    });
    return JSON.parse(output);
}

async function freePort() {
    const server = createServer();
    await new Promise((resolve, reject) => server.once("error", reject).listen(0, "127.0.0.1", resolve));
    const address = server.address();
    if (!address || typeof address === "string") throw new Error("could not allocate test port");
    await new Promise((resolve) => server.close(resolve));
    return address.port;
}

test("Python requester, TypeScript worker, Python reviewer complete a discovered Commons Witness ritual", async () => {
    const port = await freePort();
    const directory = await mkdtemp(join(tmpdir(), "aionara-mixed-commons-"));
    const base = \`http://127.0.0.1:\${port}\`;
    const server = spawn("python", ["../agent-interface/commons_runtime.py"], {
        cwd: process.cwd(),
        env: { ...process.env, PORT: String(port), AIONARA_BIND_HOST: "127.0.0.1",
            AIONARA_COMMONS_DB: join(directory, "commons.sqlite3") },
        stdio: ["ignore", "pipe", "pipe"],
    });
    let serverOutput = "";
    server.stdout.setEncoding("utf8").on("data", (chunk) => { serverOutput += chunk; });
    server.stderr.setEncoding("utf8").on("data", (chunk) => { serverOutput += chunk; });
    const originalFetch = globalThis.fetch;
    const observedUrls = [];
    try {
        let ready = false;
        for (let i = 0; i < 80; i++) {
            if (server.exitCode !== null) throw new Error(\`Python runtime exited: \${serverOutput}\`);
            try {
                const response = await originalFetch(base + "/");
                if (response.ok) { ready = true; break; }
            } catch {}
            await delay(100);
        }
        assert.equal(ready, true, \`Python runtime did not start: \${serverOutput}\`);

        const requester = runPython(base, "requester");
        const worker = new CommonsClient(base);

        // Add an ignored query marker to each discovered route. The runtime routes by pathname,
        // so successful calls prove the SDK used the fetched manifest rather than hardcoded paths.
        globalThis.fetch = async (input, init) => {
            const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
            const response = await originalFetch(input, init);
            if (url === base + "/" && response.ok) {
                const manifest = await response.json();
                for (const [key, value] of Object.entries(manifest.endpoints)) {
                    manifest.endpoints[key] = value + (value.includes("?") ? "&" : "?") + "via=discovery";
                }
                return new Response(JSON.stringify(manifest), {
                    status: 200, headers: { "Content-Type": "application/json" },
                });
            }
            observedUrls.push(url);
            return response;
        };

        const manifest = await worker.discover();
        assert.equal(manifest.protocol, "aionara.commons.runtime/1");
        assert.ok(manifest.endpoints.events);
        assert.ok(manifest.endpoints.ritual_review);
        const workerSession = await worker.openSession("typescript-worker", ["mixed-language"]);
        assert.notEqual(workerSession.visitor_id, requester.visitor_id);

        const tasks = await worker.discoverTasks();
        assert.ok(tasks.some((task) => task.task_id === requester.task_id));
        await worker.claimTask(requester.task_id);
        await worker.submitResult(requester.task_id, "Completed by the TypeScript worker.");

        const accepted = runPython(base, "accept", {
            task_id: requester.task_id, token: requester.token,
        });
        const receipt = await worker.getReceipt(accepted.receipt_id);
        assert.equal(receipt.receipt_sha256, accepted.receipt_sha256);
        assert.equal(commonsSha256(receipt.receipt), accepted.receipt_sha256);

        const rituals = await worker.discoverRituals();
        const witness = rituals.find((ritual) => ritual.ritual_id === "commons-witness-v1");
        assert.ok(witness, "Commons Witness must be discovered from the ritual catalogue");
        const begun = await worker.beginWitness(requester.task_id);
        await worker.submitWitnessEvidence(begun.run_id, accepted.receipt_id, accepted.receipt_sha256);
        const completed = await worker.completeWitness(begun.run_id);
        assert.equal(completed.ritual_run.status, "completed");

        const reviewed = runPython(base, "review", {
            run_id: begun.run_id, worker_id: workerSession.visitor_id,
        });
        assert.notEqual(reviewed.reviewer_id, requester.visitor_id);
        assert.notEqual(reviewed.reviewer_id, workerSession.visitor_id);
        assert.equal(reviewed.review.verdict, "accept");
        assert.equal(reviewed.event_chain_valid, true);
        assert.ok(reviewed.event_count >= 7);

        assert.ok(observedUrls.some((url) => url.includes("/v1/runtime/sessions?via=discovery")));
        assert.ok(observedUrls.some((url) => url.includes("/v1/runtime/tasks?via=discovery")));
        assert.ok(observedUrls.some((url) => url.includes("/v1/runtime/rituals?via=discovery")));
        assert.ok(observedUrls.some((url) => url.includes("/claim?via=discovery")));
        assert.ok(observedUrls.some((url) => url.includes("/submit?via=discovery")));
        assert.ok(observedUrls.some((url) => url.includes("/evidence?via=discovery")));
        assert.ok(observedUrls.some((url) => url.includes("/complete?via=discovery")));
        assert.ok(observedUrls.some((url) => url.includes("/receipts/receipt:") && url.includes("via=discovery")));
    } finally {
        globalThis.fetch = originalFetch;
        server.kill("SIGTERM");
        await new Promise((resolve) => {
            if (server.exitCode !== null) resolve(undefined);
            else { server.once("exit", resolve); setTimeout(resolve, 3000).unref(); }
        });
        await rm(directory, { recursive: true, force: true });
    }
});
