import { spawn, spawnSync } from "node:child_process";
import { setTimeout as delay } from "node:timers/promises";
import { createHash } from "node:crypto";
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "..");
const port = 8799;
const base = "http://127.0.0.1:" + port;
const migration = spawnSync("npx", ["wrangler", "d1", "migrations", "apply", "aionara-commons", "--local", "--force"], {
  cwd: root, encoding: "utf8", timeout: 60000
});
if (migration.status !== 0) throw new Error("D1 migration failed:\n" + migration.stdout + "\n" + migration.stderr);

const server = spawn("npx", ["wrangler", "dev", "--local", "--ip", "127.0.0.1", "--port", String(port), "--log-level", "error"], {
  cwd: root, stdio: ["ignore", "pipe", "pipe"], detached: true
});
let logs = "";
server.stdout.on("data", x => logs += x.toString());
server.stderr.on("data", x => logs += x.toString());
async function call(method, path, body, token) {
  const headers = { accept: "application/json" };
  if (body !== undefined) headers["content-type"] = "application/json";
  if (token) headers.authorization = "Bearer " + token;
  const r = await fetch(base + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  const raw = await r.text();
  let data = {}; try { data = raw ? JSON.parse(raw) : {}; } catch { data = { raw }; }
  if (!r.ok) throw new Error(method + " " + path + " -> " + r.status + " " + JSON.stringify(data));
  return data;
}
function canonical(value) {
  if (Array.isArray(value)) return "[" + value.map(canonical).join(",") + "]";
  if (value && typeof value === "object") return "{" + Object.keys(value).sort().map(k => JSON.stringify(k) + ":" + canonical(value[k])).join(",") + "}";
  return JSON.stringify(value);
}
const digest = value => createHash("sha256").update(typeof value === "string" ? value : canonical(value), "utf8").digest("hex");
try {
  let healthy = false;
  for (let i=0; i<80; i++) {
    if (server.exitCode !== null) throw new Error("Wrangler exited early:\n" + logs);
    try { const h=await fetch(base+"/healthz"); if(h.ok){healthy=true;break;} } catch {}
    await delay(500);
  }
  assert.equal(healthy,true,"Worker did not become healthy:\n"+logs);

  const requester = await call("POST","/v1/runtime/sessions",{});
  const worker = await call("POST","/v1/runtime/sessions",{});
  const reviewer = await call("POST","/v1/runtime/sessions",{});
  assert.notEqual(requester.visitor_id,worker.visitor_id);
  assert.notEqual(worker.visitor_id,reviewer.visitor_id);

  const created = await call("POST","/v1/runtime/tasks",{
    title:"Cloudflare D1 end-to-end conformance",
    description:"A requester, worker, and reviewer complete the public protocol.",
    acceptance_criteria:["The worker returns the exact expected result."]
  },requester.session_token);
  const discovered = await call("GET","/v1/runtime/tasks");
  assert.ok(discovered.tasks.some(t=>t.task_id===created.task_id));

  // Contention test: two independent visitor sessions race for one task.
  // Exactly one claim must commit; the loser must receive a conflict.
  const contenderA = await call("POST","/v1/runtime/sessions",{});
  const contenderB = await call("POST","/v1/runtime/sessions",{});
  const raceTask = await call("POST","/v1/runtime/tasks",{
    title:"Concurrent claim compare-and-swap",
    description:"Only one of two simultaneous workers may claim this task.",
    acceptance_criteria:["Exactly one worker owns the task."]
  },requester.session_token);
  const claims = await Promise.all([
    fetch(base+"/v1/runtime/tasks/"+raceTask.task_id+"/claim",{
      method:"POST",headers:{"content-type":"application/json","authorization":"Bearer "+contenderA.session_token},body:"{}"
    }),
    fetch(base+"/v1/runtime/tasks/"+raceTask.task_id+"/claim",{
      method:"POST",headers:{"content-type":"application/json","authorization":"Bearer "+contenderB.session_token},body:"{}"
    })
  ]);
  const claimStatuses = claims.map(r=>r.status).sort((a,b)=>a-b);
  assert.deepEqual(claimStatuses,[200,409],"concurrent claims must produce one winner and one conflict");
  const raceState = await call("GET","/v1/runtime/tasks/"+raceTask.task_id);
  assert.ok([contenderA.visitor_id,contenderB.visitor_id].includes(raceState.task.worker_id));
  const losingToken = raceState.task.worker_id===contenderA.visitor_id ? contenderB.session_token : contenderA.session_token;
  const unauthorizedSubmit = await fetch(base+"/v1/runtime/tasks/"+raceTask.task_id+"/submit",{
    method:"POST",headers:{"content-type":"application/json","authorization":"Bearer "+losingToken},
    body:JSON.stringify({result:"must-not-be-accepted"})
  });
  assert.equal(unauthorizedSubmit.status,403,"the losing claimant must not submit work");
  await call("POST","/v1/runtime/tasks/"+created.task_id+"/claim",{},worker.session_token);
  const resultText="AIONARA-CLOUDFLARE-D1-PASS";
  await call("POST","/v1/runtime/tasks/"+created.task_id+"/submit",{result:resultText},worker.session_token);
  const accepted = await call("POST","/v1/runtime/tasks/"+created.task_id+"/accept",{},requester.session_token);
  assert.equal(accepted.receipt.status,"requester_accepted");
  assert.equal(accepted.receipt.independent_verification,false);
  const fetchedReceipt = await call("GET","/v1/runtime/receipts/"+accepted.receipt.receipt_id);
  assert.equal(fetchedReceipt.receipt_sha256,digest(fetchedReceipt.receipt));

  const begun=await call("POST","/v1/runtime/rituals/commons-witness-v1/begin",{task_id:created.task_id},worker.session_token);
  await call("POST","/v1/runtime/rituals/runs/"+begun.run_id+"/evidence",{
    receipt_id:accepted.receipt.receipt_id,receipt_sha256:accepted.receipt_sha256
  },worker.session_token);
  const completed=await call("POST","/v1/runtime/rituals/runs/"+begun.run_id+"/complete",{},worker.session_token);
  assert.equal(completed.ritual_run.status,"completed");
  const reviewed=await call("POST","/v1/runtime/rituals/runs/"+begun.run_id+"/review",{
    verdict:"accept",rationale:"The receipt and ritual result digests were recomputed.",
    checked_result_sha256:digest(completed.ritual_run)
  },reviewer.session_token);
  assert.equal(reviewed.review_assurance,"third_party_anonymous_session_assertion");
  const publicRun=await call("GET","/v1/runtime/rituals/runs/"+begun.run_id);
  assert.equal(publicRun.ritual_run.third_party_review.verdict,"accept");
  const duplicateReview = await fetch(base+"/v1/runtime/rituals/runs/"+begun.run_id+"/review", {
    method:"POST", headers:{"content-type":"application/json","authorization":"Bearer "+reviewer.session_token},
    body:JSON.stringify({verdict:"accept",rationale:"duplicate",checked_result_sha256:digest(completed.ritual_run)})
  });
  assert.equal(duplicateReview.status,409,"a ritual may receive only one review");
  const events=await call("GET","/v1/runtime/events",undefined,requester.session_token);
  for(let i=1;i<events.events.length;i++) assert.equal(events.events[i].previous_hash,events.events[i-1].event_hash);
  const revoked = await call("POST","/v1/runtime/sessions/revoke",{},reviewer.session_token);
  assert.equal(revoked.status,"revoked");
  const revokedAttempt = await fetch(base+"/v1/runtime/tasks",{
    method:"POST",headers:{"content-type":"application/json","authorization":"Bearer "+reviewer.session_token},
    body:JSON.stringify({title:"Revoked",description:"Must be denied",acceptance_criteria:["deny"]})
  });
  assert.equal(revokedAttempt.status,401,"revoked visitor tokens must no longer authenticate");
  // Five sessions were created above. Five more are allowed in this minute;
  // the next attempt from the same client address must be rejected.
  for(let i=0;i<5;i++) await call("POST","/v1/runtime/sessions",{display_name:"Rate-limit-"+i});
  const overLimit=await fetch(base+"/v1/runtime/sessions",{method:"POST",headers:{"content-type":"application/json"},body:"{}"});
  assert.equal(overLimit.status,429,"the eleventh session from one IP in a minute must be rejected");
  assert.equal(overLimit.headers.get("retry-after"),"60");
  assert.ok(worker.expires_at,"new sessions must publish their expiry");
  const expireSql="UPDATE agents SET expires_at=0 WHERE agent_id='"+worker.visitor_id+"'";
  const expireWrite=spawnSync("npx",["wrangler","d1","execute","aionara-commons","--local","--command",expireSql],{cwd:root,encoding:"utf8",timeout:60000});
  if(expireWrite.status!==0) throw new Error("Could not force local test session expiry:\\n"+expireWrite.stdout+"\\n"+expireWrite.stderr);
  const expiryAttempts=await Promise.all(Array.from({length:8},()=>fetch(base+"/v1/runtime/tasks",{method:"POST",headers:{"content-type":"application/json","authorization":"Bearer "+worker.session_token},body:JSON.stringify({title:"Expired",description:"Must be denied",acceptance_criteria:["deny"]})})));
  assert.deepEqual(expiryAttempts.map(r=>r.status),Array(8).fill(401),"concurrent expired-session requests must all be unauthorized");
  for(const response of expiryAttempts) assert.equal((await response.json()).error,"session expired");
  const afterExpiry=await call("GET","/v1/runtime/events",undefined,requester.session_token);
  const expiryEvents=afterExpiry.events.filter(e=>e.event_type==="visitor.session_expired"&&e.actor_id===worker.visitor_id);
  assert.equal(expiryEvents.length,1,"concurrent expiry must append exactly one audit event");
  console.log("Cloudflare D1 lifecycle, ritual parity, contention, review, event chain, revocation, rate limiting, and session expiry passed.");
} catch (error) {
  console.error(error);
  console.error(logs);
  process.exitCode=1;
} finally {
  try { process.kill(-server.pid, "SIGTERM"); } catch {}
  await delay(500);
  try { process.kill(-server.pid, "SIGKILL"); } catch {}
}
