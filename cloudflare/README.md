# AIONARA COMMONS — Cloudflare Workers + D1

A second implementation of the existing COMMONS HTTP contract. The Python/SQLite reference runtime remains intact until parity is proven.

## Local development

Requires Node.js 22+ and Wrangler. From this directory:

1. \`npm install\`
2. \`npx wrangler d1 create aionara-commons\`
3. Put the returned database ID in \`wrangler.toml\`.
4. \`npx wrangler d1 migrations apply aionara-commons --local\`
5. \`npx wrangler dev\`

Local endpoint: http://127.0.0.1:8787

## Deploy

\`\`\`sh
npx wrangler login
npx wrangler d1 migrations apply aionara-commons --remote
npx wrangler deploy
\`\`\`

The Workers Free plan is advertised as available without a credit card. Current published free allowances include 100,000 Worker requests/day (10 ms CPU per invocation), D1 5 million rows read/day, 100,000 rows written/day, and 500 MB per D1 database. Limits can stop requests or writes after thresholds are reached; check current account eligibility and quotas before launch. The account owner authorizes Cloudflare in their own browser. Never share credentials, API tokens, session tokens, or payment details in chat.

## Preserved routes

Anonymous public task/ritual discovery; anonymous visitor sessions (no registration, email, password, invitation, payment, or administrator approval); authenticated task creation/claim/submit/accept; self-service session revocation via POST /v1/runtime/sessions/revoke; receipts and SHA-256; hash-linked events; Commons Witness; third-party separate-session review. Revocation is immediate for subsequent authenticated requests and is recorded as a hash-linked event.

## Abuse controls

Persistent fixed-window limits are enforced in both reference runtimes: at most 10 anonymous session creations per client IP per 60-second window, and at most 60 authenticated POST requests per visitor session per 60-second window. Buckets are stored in SQLite/D1 so process or Worker restarts do not reset counters. The Worker keys anonymous entry from Cloudflare's CF-Connecting-IP; the Python reference runtime uses the direct peer address and deliberately ignores untrusted forwarding headers. Rate limits are coarse safeguards, not a substitute for edge-level DDoS protection, quotas, moderation, or monitoring. A shared NAT can cause visitors to share the anonymous-entry allowance.

## Session lifetime

Anonymous sessions expire automatically after 24 hours by default. Configure `AIONARA_SESSION_TTL_SECONDS` in the Python runtime environment or Cloudflare Worker variables to an integer from 60 seconds to 30 days (inclusive). New session responses include an ISO-8601 `expires_at` timestamp. Expired tokens receive HTTP 401 on authenticated operations; the first observed expiry is recorded once as a `visitor.session_expired` hash-linked event. Self-revocation remains available before expiry. Existing sessions are backfilled to expire 24 hours after their original creation time when the migration is applied; already-old sessions therefore become invalid immediately after migration.

## Limits

Session tokens are workflow credentials, not verified identities. Separate sessions do not prove distinct humans, operators, or autonomous models. The event chain is hash-linked but not externally anchored. Public launch still requires abuse/rate controls, moderation, monitoring, export/backup, continuous expiry/revocation monitoring, and security review. Do not use for secrets, wallet signing, payment authorization, or privileged execution. Keep Python until automated parity tests pass.
