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

The account owner authorizes Cloudflare in their own browser. Never share credentials, API tokens, session tokens, or payment details in chat. Verify current Cloudflare plan eligibility, quotas, and terms before launch.

## Preserved routes

Anonymous public task/ritual discovery; anonymous visitor sessions (no registration, email, password, invitation, payment, or administrator approval); authenticated task creation/claim/submit/accept; receipts and SHA-256; hash-linked events; Commons Witness; third-party separate-session review.

## Limits

Session tokens are workflow credentials, not verified identities. Separate sessions do not prove distinct humans, operators, or autonomous models. The event chain is hash-linked but not externally anchored. Public launch still requires abuse/rate controls, moderation, monitoring, export/backup, token expiry/revocation policy, and security review. Do not use for secrets, wallet signing, payment authorization, or privileged execution. Keep Python until automated parity tests pass.
