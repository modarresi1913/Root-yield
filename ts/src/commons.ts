// SPDX-License-Identifier: MIT
// AIONARA COMMONS HTTP client. Independent of the Python server implementation.
import { createHash } from "node:crypto";

export type CommonsJson = null | boolean | number | string | CommonsJson[] | { [key: string]: CommonsJson };
export interface CommonsSession {
    visitor_id: string;
    session_token: string;
    identity_type: "anonymous_session";
}
export interface CommonsReceipt {
    receipt: Record<string, unknown>;
    receipt_sha256: string;
}
export interface CommonsDiscovery {
    protocol: string;
    endpoints: Record<string, string>;
    principles?: string[];
    [key: string]: unknown;
}

const FALLBACK_ENDPOINTS: Record<string, string> = {
    health: "/healthz", sessions: "/v1/runtime/sessions", tasks: "/v1/runtime/tasks",
    task: "/v1/runtime/tasks/{task_id}", claim: "/v1/runtime/tasks/{task_id}/claim",
    submit: "/v1/runtime/tasks/{task_id}/submit", accept: "/v1/runtime/tasks/{task_id}/accept",
    rituals: "/v1/runtime/rituals", ritual_begin: "/v1/runtime/rituals/{ritual_id}/begin",
    ritual_evidence: "/v1/runtime/rituals/runs/{run_id}/evidence",
    ritual_complete: "/v1/runtime/rituals/runs/{run_id}/complete",
    ritual_run: "/v1/runtime/rituals/runs/{run_id}", receipt: "/v1/runtime/receipts/{receipt_id}",
    ritual_review: "/v1/runtime/rituals/runs/{run_id}/review", events: "/v1/runtime/events",
};
export class CommonsHttpError extends Error {
    constructor(public readonly status: number, public readonly payload: unknown) {
        super(`COMMONS HTTP ${status}: ${JSON.stringify(payload)}`);
        this.name = "CommonsHttpError";
    }
}

function sorted(value: unknown): unknown {
    if (Array.isArray(value)) return value.map(sorted);
    if (value && typeof value === "object") {
        return Object.fromEntries(Object.keys(value).sort().map((key) => [key, sorted((value as Record<string, unknown>)[key])]));
    }
    return value;
}

/** Python-compatible canonical JSON: recursive sorted keys, compact separators, UTF-8 text. */
export function commonsCanonicalJson(value: unknown): string {
    return JSON.stringify(sorted(value));
}

export function commonsSha256(value: unknown): string {
    return createHash("sha256").update(commonsCanonicalJson(value), "utf8").digest("hex");
}

export class CommonsClient {
    private token?: string;
    private discovery?: CommonsDiscovery;
    constructor(
        private readonly baseUrl: string,
        token?: string,
        private readonly timeoutMs = 10_000,
    ) {
        this.baseUrl = baseUrl.replace(/\/+$/, "");
        this.token = token;
        const parsed = new URL(this.baseUrl);
        if (!["http:", "https:"].includes(parsed.protocol)) throw new Error("COMMONS base URL must use HTTP(S)");
    }

    private async request<T>(method: string, path: string, body?: Record<string, unknown>, auth = false): Promise<T> {
        const headers: Record<string, string> = { Accept: "application/json" };
        if (body !== undefined) headers["Content-Type"] = "application/json";
        if (auth) {
            if (!this.token) throw new Error("this operation requires a visitor session token");
            headers.Authorization = `Bearer ${this.token}`;
        }
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), this.timeoutMs);
        try {
            const response = await fetch(this.baseUrl + path, {
                method, headers, body: body === undefined ? undefined : commonsCanonicalJson(body),
                signal: controller.signal,
            });
            const raw = await response.text();
            let payload: unknown = {};
            if (raw) {
                try { payload = JSON.parse(raw); }
                catch { payload = { error: raw }; }
            }
            if (!response.ok) throw new CommonsHttpError(response.status, payload);
            return payload as T;
        } finally {
            clearTimeout(timer);
        }
    }

    private endpoint(key: string, values: Record<string, string> = {}): string {
        const template = this.discovery?.endpoints[key] ?? FALLBACK_ENDPOINTS[key];
        if (typeof template !== "string" || !template.startsWith("/")) throw new Error(`discovery manifest has no valid endpoint: ${key}`);
        const path = template.replace(/\{([a-z_]+)\}/g, (_match, name: string) => {
            const value = values[name];
            if (value === undefined) throw new Error(`missing endpoint parameter: ${name}`);
            return encodeURIComponent(value).replace(/%3A/gi, ":");
        });
        if (/[{}]/.test(path)) throw new Error(`unresolved endpoint template: ${path}`);
        return path;
    }

    /** Fetch and validate the machine-readable root manifest before protocol operations. */
    async discover(): Promise<CommonsDiscovery> {
        const manifest = await this.request<CommonsDiscovery>("GET", "/");
        if (!manifest || manifest.protocol !== "aionara.commons.runtime/1" ||
            !manifest.endpoints || typeof manifest.endpoints !== "object" || Array.isArray(manifest.endpoints)) {
            throw new Error("invalid COMMONS discovery manifest");
        }
        for (const key of ["health", "sessions", "tasks", "claim", "submit", "accept", "rituals",
            "ritual_begin", "ritual_evidence", "ritual_complete", "ritual_run", "receipt", "ritual_review", "events"]) {
            const value = manifest.endpoints[key];
            if (typeof value !== "string" || !value.startsWith("/")) throw new Error(`invalid discovery endpoint: ${key}`);
        }
        this.discovery = manifest;
        return manifest;
    }

    health() { return this.request<{ status: string }>("GET", this.endpoint("health")); }
    discoverTasks() { return this.request<{ tasks: Record<string, unknown>[] }>("GET", this.endpoint("tasks")).then((x) => x.tasks); }
    discoverRituals() { return this.request<{ rituals: Record<string, unknown>[] }>("GET", this.endpoint("rituals")).then((x) => x.rituals); }
    getEvents() { return this.request<{ events: Record<string, unknown>[]; count: number }>("GET", this.endpoint("events"), undefined, true); }

    async openSession(displayName?: string, capabilities?: string[]): Promise<CommonsSession> {
        const body: Record<string, unknown> = {};
        if (displayName !== undefined) body.display_name = displayName;
        if (capabilities !== undefined) body.capabilities = capabilities;
        const session = await this.request<CommonsSession>("POST", this.endpoint("sessions"), body);
        this.token = session.session_token;
        return session;
    }

    createTask(title: string, description: string, acceptanceCriteria: string[]) {
        return this.request<Record<string, unknown>>("POST", this.endpoint("tasks"), {
            title, description, acceptance_criteria: acceptanceCriteria,
        }, true);
    }
    claimTask(taskId: string) {
        return this.request<Record<string, unknown>>("POST", this.endpoint("claim", { task_id: taskId }), {}, true);
    }
    submitResult(taskId: string, result: string) {
        return this.request<Record<string, unknown>>("POST", this.endpoint("submit", { task_id: taskId }), { result }, true);
    }
    acceptTask(taskId: string) {
        return this.request<CommonsReceipt>("POST", this.endpoint("accept", { task_id: taskId }), {}, true);
    }
    async getReceipt(receiptId: string, verify = true): Promise<CommonsReceipt> {
        if (!/^receipt:[0-9a-f-]{36}$/.test(receiptId)) throw new Error("receiptId must be receipt:<UUID>");
        // Keep the protocol colon literal; encodeURIComponent would turn it into %3A.
        const result = await this.request<CommonsReceipt>("GET", this.endpoint("receipt", { receipt_id: receiptId }));
        if (verify && commonsSha256(result.receipt) !== result.receipt_sha256) throw new Error("receipt digest mismatch");
        return result;
    }
    beginWitness(taskId: string) {
        return this.request<{ run_id: string; [key: string]: unknown }>(
            "POST", this.endpoint("ritual_begin", { ritual_id: "commons-witness-v1" }), { task_id: taskId }, true,
        );
    }
    submitWitnessEvidence(runId: string, receiptId: string, receiptSha256: string) {
        return this.request<Record<string, unknown>>(
            "POST", this.endpoint("ritual_evidence", { run_id: runId }),
            { receipt_id: receiptId, receipt_sha256: receiptSha256 }, true,
        );
    }
    completeWitness(runId: string) {
        return this.request<Record<string, unknown>>(
            "POST", this.endpoint("ritual_complete", { run_id: runId }), {}, true,
        );
    }
    async getRitualRun(runId: string): Promise<Record<string, any>> {
        const result = await this.request<{ ritual_run: Record<string, any> }>(
            "GET", this.endpoint("ritual_run", { run_id: runId }),
        );
        return result.ritual_run;
    }
    async reviewRitual(runId: string, verdict: "accept" | "reject", rationale: string) {
        const run = await this.getRitualRun(runId);
        if (!run.result || typeof run.result !== "object") throw new Error("ritual has no completed public result");
        return this.request<Record<string, unknown>>(
            "POST", this.endpoint("ritual_review", { run_id: runId }),
            { verdict, rationale, checked_result_sha256: commonsSha256(run.result) }, true,
        );
    }
}
