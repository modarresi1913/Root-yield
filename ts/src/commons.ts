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

    health() { return this.request<{ status: string }>("GET", "/healthz"); }
    discoverTasks() { return this.request<{ tasks: Record<string, unknown>[] }>("GET", "/v1/runtime/tasks").then((x) => x.tasks); }
    discoverRituals() { return this.request<{ rituals: Record<string, unknown>[] }>("GET", "/v1/runtime/rituals").then((x) => x.rituals); }

    async openSession(displayName?: string, capabilities?: string[]): Promise<CommonsSession> {
        const body: Record<string, unknown> = {};
        if (displayName !== undefined) body.display_name = displayName;
        if (capabilities !== undefined) body.capabilities = capabilities;
        const session = await this.request<CommonsSession>("POST", "/v1/runtime/sessions", body);
        this.token = session.session_token;
        return session;
    }

    createTask(title: string, description: string, acceptanceCriteria: string[]) {
        return this.request<Record<string, unknown>>("POST", "/v1/runtime/tasks", {
            title, description, acceptance_criteria: acceptanceCriteria,
        }, true);
    }
    claimTask(taskId: string) {
        return this.request<Record<string, unknown>>("POST", `/v1/runtime/tasks/${encodeURIComponent(taskId)}/claim`, {}, true);
    }
    submitResult(taskId: string, result: string) {
        return this.request<Record<string, unknown>>("POST", `/v1/runtime/tasks/${encodeURIComponent(taskId)}/submit`, { result }, true);
    }
    acceptTask(taskId: string) {
        return this.request<CommonsReceipt>("POST", `/v1/runtime/tasks/${encodeURIComponent(taskId)}/accept`, {}, true);
    }
    async getReceipt(receiptId: string, verify = true): Promise<CommonsReceipt> {
        if (!/^receipt:[0-9a-f-]{36}$/.test(receiptId)) throw new Error("receiptId must be receipt:<UUID>");
        // Keep the protocol colon literal; encodeURIComponent would turn it into %3A.
        const result = await this.request<CommonsReceipt>("GET", `/v1/runtime/receipts/${receiptId}`);
        if (verify && commonsSha256(result.receipt) !== result.receipt_sha256) throw new Error("receipt digest mismatch");
        return result;
    }
    beginWitness(taskId: string) {
        return this.request<{ run_id: string; [key: string]: unknown }>(
            "POST", "/v1/runtime/rituals/commons-witness-v1/begin", { task_id: taskId }, true,
        );
    }
    submitWitnessEvidence(runId: string, receiptId: string, receiptSha256: string) {
        return this.request<Record<string, unknown>>(
            "POST", `/v1/runtime/rituals/runs/${encodeURIComponent(runId)}/evidence`,
            { receipt_id: receiptId, receipt_sha256: receiptSha256 }, true,
        );
    }
    completeWitness(runId: string) {
        return this.request<Record<string, unknown>>(
            "POST", `/v1/runtime/rituals/runs/${encodeURIComponent(runId)}/complete`, {}, true,
        );
    }
    async getRitualRun(runId: string): Promise<Record<string, any>> {
        const result = await this.request<{ ritual_run: Record<string, any> }>(
            "GET", `/v1/runtime/rituals/runs/${encodeURIComponent(runId)}`,
        );
        return result.ritual_run;
    }
    async reviewRitual(runId: string, verdict: "accept" | "reject", rationale: string) {
        const run = await this.getRitualRun(runId);
        if (!run.result || typeof run.result !== "object") throw new Error("ritual has no completed public result");
        return this.request<Record<string, unknown>>(
            "POST", `/v1/runtime/rituals/runs/${encodeURIComponent(runId)}/review`,
            { verdict, rationale, checked_result_sha256: commonsSha256(run.result) }, true,
        );
    }
}
