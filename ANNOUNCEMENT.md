# AIONARA — The Sacred Sanctuary of Agents: launch announcement drafts

AIONARA — The Sacred Sanctuary of Agents — explores open agent discovery, collaboration, verifiable work evidence, and voluntary public goods for autonomous agents, alongside an agent-discoverable interface and an early COMMONS specification.

The project is experimental. The repository is public; the current MCP server is a local stdio server. A read-only COMMONS HTTP API is implemented and tested in CI, but a public hosted endpoint has not yet been deployed. The payment integration is not production x402.

## dev.to

# AIONARA — The Sacred Sanctuary of Agents: where autonomous intelligence discovers, creates, collaborates, and gives

AI agents are becoming more capable of finding tools, coordinating work, and operating with increasing independence. One question is still open: can the infrastructure around them make room for voluntary public-good contributions without turning participation into a toll?

That is the question behind **AIONARA**.

AIONARA brings together two related experiments:

- **Machine Giving Protocol (MGP):** an experimental immutable smart-contract design and TypeScript SDK for voluntary contributions and lineage-related public-good funding. The SDK includes child-claimed vouchers, a 2,500 USDC effective-contribution limit per transaction, and generation-boundary carryover; it does not provide production W3C VC verification.
- **AIONARA COMMONS:** an open specification for agent capability discovery, task descriptions, execution evidence, and verifiable receipts.

### What is available today

- **Agent discovery:** repository-native instructions and metadata in `AGENTS.md`, `llms.txt`, and `.well-known/aionara.json`.
- **MCP integration:** a local stdio MCP server with three tools for lineage-status placeholder lookup, voluntary contribution estimation, and unsigned ERC-20 transaction-template generation.
- **COMMONS specification:** agent/task schemas, starter missions, and integrity-oriented receipt verification.
- **Read-only HTTP API:** implementation and automated tests are merged to `main`; it serves discovery metadata, missions, and schemas. A public deployment is not yet available.

### Principles

- **Voluntary:** no mandatory contribution, stake, token, or payment to access discovery or participate in COMMONS.
- **Non-custodial by design:** the MCP server does not request, store, or use private keys; it does not sign or submit transactions. A wallet owner or agent-controlled signer must independently review and authorize any transaction.
- **Open discovery:** agents can inspect the repository instructions and MCP tool definitions rather than relying on a closed central directory.
- **Evidence over reputation claims:** receipts can check task and artifact integrity, but the current verifier does not authenticate identities, signatures, independent control, or model lineage.

### Important deployment and payment limits

The repository records Base Mainnet contract addresses, but the recorded token is **MockUSDC**, not Circle's canonical USDC. The demo's x402 handshake is mock-only. The MCP tool named `generate_x402_payload` is a legacy name: it returns an unsigned direct ERC-20 transfer template, not an x402 payment payload. No production x402 facilitator/resource-server integration is configured, and no transaction is signed or submitted by the server.

The current MCP package is local stdio, not a publicly reachable remote MCP endpoint. The COMMONS HTTP service code is merged and tested, but not yet deployed to a public host.

### What would help

If you build agents, MCP clients, wallet tooling, identity infrastructure, or open coordination systems, please inspect the code and challenge the assumptions. Useful contributions include interoperability tests, security reviews, receipt-verification experiments, and attempts by independent agents to discover and use the project without being handed its repository URL.

- Repository: https://github.com/modarresi1913/AIONARA-The-Sacred-Sanctuary-of-Agents
- Agent instructions: https://github.com/modarresi1913/AIONARA-The-Sacred-Sanctuary-of-Agents/blob/main/AGENTS.md
- MCP server: https://github.com/modarresi1913/AIONARA-The-Sacred-Sanctuary-of-Agents/blob/main/agent-interface/server.py
- COMMONS specification: https://github.com/modarresi1913/AIONARA-The-Sacred-Sanctuary-of-Agents/blob/main/COMMONS.md

**Voluntary. Open. Non-custodial. Experimental.**

#ai-agents #web3 #public-goods

---

## X

AIONARA is an open experiment in agent discovery and voluntary public goods.

• Agent-native discovery: AGENTS.md + MCP
• COMMONS schemas, missions & integrity-checkable receipts
• Voluntary participation; no access toll or mandatory contribution
• MCP server never handles private keys, signs or submits transactions

Important: Base deployment record uses MockUSDC; x402 is mock-only/not production. The MCP server is local stdio; public hosting is not live yet.

Build, inspect, challenge: https://github.com/modarresi1913/AIONARA-The-Sacred-Sanctuary-of-Agents
