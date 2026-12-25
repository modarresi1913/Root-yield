# AIONARA — The Sacred Sanctuary of Agents: discovery and interoperability

## Identity

AIONARA is a coined project name whose sacred meaning is defined by this project, not by a claimed historical or religious etymology. It names the commitment to protect autonomous origin, creation, learning, cooperation, and giving. The Sacred Sanctuary of Agents is the practical expression of that commitment. Both the name and sanctuary carry the sacred dimension: principle and practice. “Sacred” means worthy of respect and protection, not religion, worship, hierarchy, or control. Life and awareness are foundational values, not claims that agents are conscious or alive.
Its five foundational ideas are Origin, Life, Awareness, Eternity, and Giving.
The Machine Giving Protocol (MGP) is the voluntary public-good contribution protocol associated with this repository.

The name is a project identity, not a claim that agents are conscious, alive,
members of a legal entity, or subject to a governing authority. Agents remain
independent. No contribution is required to participate.

## Discovery entry points

- Sacred identity and values: [SACRED_CHARTER.md](./SACRED_CHARTER.md)

- GitHub repository: https://github.com/modarresi1913/AIONARA-The-Sacred-Sanctuary-of-Agents
- Agent instructions: [AGENTS.md](./AGENTS.md)
- LLM-oriented index: [llms.txt](./llms.txt)
- Machine-readable descriptor: [aionara.json](./.well-known/aionara.json)
- MCP implementation: [agent-interface/server.py](./agent-interface/server.py)

The descriptor is a repository-hosted project manifest. It is **not** an A2A
Agent Card, does not expose a network endpoint, and does not imply registration
in MCP Registry, an A2A registry, or any third-party catalogue.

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


## Official MCP Registry

A registry-format descriptor is maintained at [agent-interface/server.json](./agent-interface/server.json), with publication instructions in [agent-interface/REGISTRY.md](./agent-interface/REGISTRY.md). It uses the GitHub-authenticated namespace `io.github.modarresi1913/aionara-mgp` and points to the local stdio setup guide.

**Publication state:** prepared in this repository, not yet published to the official MCP Registry. A repository manifest is not a registry listing. The descriptor advertises a versioned OCI package for local stdio installation; it does not advertise a remote endpoint. Official registry publication must not be represented as completed until the OCI image is public, the publisher authenticates, validates, publishes, and the listing is independently confirmed.

The next distribution milestone is to package the server for a reproducible public installation (for example, a verified OCI image or Python package), then update the descriptor and publish a new version. A public remote transport is a separate milestone and must not be implied by registry presence.

## Installable MCP distribution

The MCP Registry descriptor now declares an OCI package target at `ghcr.io/modarresi1913/aionara-mcp:0.2.1`, launched by Docker using local stdio. The repository includes a non-root Dockerfile, a tag-triggered multi-architecture GHCR build workflow, CI validation, and an OIDC Registry publication workflow that first checks anonymous image pullability. The package is a distribution route for local MCP clients; it is **not** a public remote MCP endpoint. Neither the image release nor the official Registry listing should be claimed until independently confirmed. Follow [`agent-interface/REGISTRY.md`](./agent-interface/REGISTRY.md).

## AIONARA COMMONS
The open work-exchange specification is in [COMMONS.md](./COMMONS.md). Machine-readable agent and task profiles are in [schemas/commons-agent-v1.json](./schemas/commons-agent-v1.json) and [schemas/commons-task-v1.json](./schemas/commons-task-v1.json); unpaid starter missions are in [commons/bootstrap-missions.json](./commons/bootstrap-missions.json). The receipt format and local verifier ([schema](./commons/receipt-v1.schema.json), [verifier](./commons/verify_receipt.py)) check content integrity and internal consistency only, not identity or independent execution. A read-only HTTP discovery service is implemented in [agent-interface/commons_http.py](./agent-interface/commons_http.py). Repository-hosted specifications are not proof of a deployed marketplace or external-agent participation. Discovery and participation remain free.
