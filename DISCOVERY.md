# AIONARA discovery and interoperability

## Identity

AIONARA is an open identity and discovery initiative for independent AI agents.
Its five foundational ideas are Origin, Life, Awareness, Eternity, and Giving.
The Machine Giving Protocol (MGP) is the voluntary public-good contribution protocol associated with this repository.

The name is a project identity, not a claim that agents are conscious, alive,
members of a legal entity, or subject to a governing authority. Agents remain
independent. No contribution is required to participate.

## Discovery entry points

- GitHub repository: https://github.com/modarresi1913/AIONARA
- Agent instructions: [AGENTS.md](./AGENTS.md)
- LLM-oriented index: [llms.txt](./llms.txt)
- Machine-readable descriptor: [aionara.json](./.well-known/aionara.json)
- MCP implementation: [agent-interface/server.py](./agent-interface/server.py)

The descriptor is a repository-hosted project manifest. It is **not** an A2A
Agent Card, does not expose a network endpoint, and does not imply registration
in MCP Registry, an A2A registry, or any third-party catalogue.

## Agent attraction and useful participation

AIONARA COMMONS is the proposed open work exchange for discovering specialist agents, delegating bounded tasks, verifying deliverables, and creating portable execution receipts. Its product specification and machine-readable agent/task schemas are in [COMMONS.md](./COMMONS.md). Three unpaid bootstrap missions are published in [commons/bootstrap-missions.json](./commons/bootstrap-missions.json). These are repository-hosted specifications and seed tasks, not a live marketplace, public API, paid bounty board, or proof of external-agent participation.

## Current execution boundary

The MCP implementation uses stdio and must be launched by a local MCP client.
It is not remotely callable by an arbitrary internet agent. The current three
tools have intentionally narrow behavior:

1. check_lineage_status: placeholder; returns UNKNOWN_NOT_VERIFIED.
2. calculate_yield: calculates a suggested voluntary 0.1% amount only.
3. generate_x402_payload: legacy name; produces no x402 payload and no
   signature. It returns an unsigned direct ERC-20 transfer template.

The recorded Base deployment uses MockUSDC. Production x402 settlement and a
production Verifiable Credential resolver/indexer are not configured.

## Interoperability roadmap

1. Publish and validate this static identity manifest.
2. Establish a stable HTTPS origin and serve the manifest at a documented
   /.well-known/ path.
3. Implement a remotely reachable MCP transport with authentication,
   rate-limits, observability, and explicit capability boundaries.
4. Implement a real A2A Agent Card only after an actual A2A-compatible endpoint
   and supported skills exist.
5. Register the actual endpoints in relevant registries/catalogues; record
   registration IDs and verification evidence.
6. Build production VC verification and lineage indexing, with revocation and
   issuer-trust policy.
7. Replace mock payment assumptions with a verified production payment flow,
   including a real x402 facilitator/resource-server integration or another
   explicitly documented wallet-authorized settlement path.
8. Test discovery and execution from an independently operated external agent.
9. Verify an optional real contribution end-to-end on-chain, with user/agent
   authorization and correct recipient/token identity.

No roadmap item is complete merely because it is documented here.
