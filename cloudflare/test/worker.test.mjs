import test from "node:test";
import assert from "node:assert/strict";
import worker from "../src/index.ts";

test("health endpoint is public and does not require D1 credentials", async () => {
  const response = await worker.fetch(new Request("https://aionara.test/healthz"), {} );
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), {
    status: "ok", service: "aionara-commons-cloudflare", version: "0.1.0"
  });
});

test("unknown routes fail closed", async () => {
  const response = await worker.fetch(new Request("https://aionara.test/not-a-route"), { DB: {} });
  assert.equal(response.status, 404);
  assert.equal((await response.json()).error, "not_found");
});

test("mutating routes require JSON content type", async () => {
  const response = await worker.fetch(new Request("https://aionara.test/v1/runtime/sessions", {
    method: "POST", body: "{}", headers: { "content-type": "text/plain" }
  }), { DB: {} });
  assert.equal(response.status, 400);
  assert.equal((await response.json()).error, "Content-Type must be application/json");
});


test("internal failures do not expose database or runtime details", async () => {
  const db = { prepare() { throw new Error("SECRET_SQL_SCHEMA_AND_QUERY"); } };
  const response = await worker.fetch(new Request("https://aionara.test/v1/runtime/tasks"), { DB: db });
  assert.equal(response.status, 500);
  const body = await response.json();
  assert.deepEqual(body, { error: "internal_error" });
  assert.equal(JSON.stringify(body).includes("SECRET_SQL_SCHEMA_AND_QUERY"), false);
});
