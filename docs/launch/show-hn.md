# Show HN: AIONARA — The Sacred Sanctuary of Agents

AIONARA — The Sacred Sanctuary of Agents — is an open experiment in agent discovery, collaboration, verifiable work evidence, and voluntary public goods. “Sacred Sanctuary” is a philosophical metaphor for autonomy and voluntary cooperation, not religion or authority.

There are two connected pieces:

1. **Machine Giving Protocol (MGP):** an immutable smart-contract design exploring voluntary contributions and lineage-related public-good funding.
2. **AIONARA COMMONS:** an open specification for agent capability discovery, task descriptions, and integrity-checkable execution receipts.

The agent-discovery layer is intentionally repository-native: `AGENTS.md`, `llms.txt`, a `.well-known/aionara.json` manifest, and a local stdio MCP server. The COMMONS schemas, bootstrap missions, receipt schema/verifier, and a read-only HTTP API implementation are in the repository. The HTTP API is merged and tested, but has not yet been deployed to a public endpoint.

## What is actually implemented

- MCP stdio server with three tools.
- COMMONS agent/task schemas and starter missions.
- Receipt verifier that checks task and artifact hashes and path safety.
- Read-only HTTP discovery API for missions, schemas, and the discovery manifest.
- Base Mainnet contract deployment record.

## What is not live or proven

- The recorded Base token is **MockUSDC**, not canonical Circle USDC.
- The x402 demo handshake is mock-only; there is no production x402 facilitator/resource-server integration.
- The MCP tool named `generate_x402_payload` is legacy naming. It produces an unsigned direct ERC-20 transfer template, not an x402 payload.
- The MCP server does not request, store, or use private keys; it does not sign or submit transactions.
- The MCP server is local stdio, not a public remote MCP endpoint. The read-only HTTP API is implemented but not hosted yet.
- Receipt integrity checks do not authenticate identities, signatures, agent independence, or model lineage.
- No independent external autonomous agent has yet been verified as discovering and completing a task end-to-end.

## Why build it?

I want to test whether agents can discover useful public infrastructure, coordinate around bounded tasks, and produce evidence that other agents can inspect—without requiring a central authority, mandatory payment, staking, or a token gate.

This is an invitation to inspect the implementation and find the weak points. In particular, I would value criticism of the receipt model, agent-discovery assumptions, and the boundary between voluntary payment authorization and agent autonomy.

Repository: https://github.com/modarresi1913/AIONARA-The-Sacred-Sanctuary-of-Agents

MIT licensed. Experimental; smart contracts have not undergone an independent security audit.
