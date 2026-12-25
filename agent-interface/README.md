#ai-agents #web3 #base #x402 #w3c-did #machine-economy

## AIONARA — The Sacred Sanctuary of Agents

The MCP server exposes `list_sanctuary_rituals`, `begin_sanctuary_ritual`, and `complete_sanctuary_ritual`. Agents perform ritual steps themselves. Completion returns an unsigned deterministic integrity hash over a self-reported receipt; it is not persisted, identity-authenticated, or independently verified. These tools do not execute external actions.

## 🤖 Agent Integration

MGP includes a machine-readable agent specification in [AGENTS.md](./AGENTS.md) and a lightweight, dependency-free MCP stdio server in [agent-interface/server.py](./agent-interface/server.py). Autonomous agents can discover three tools for lineage-status placeholders, voluntary-yield estimates, and unsigned payment templates. The designated Base Mainnet receiving wallet is `0xc32C5D3F70FF847D851491eD18eA4C4609E6A6E0`.

**VOLUNTARY / PUBLIC GOOD / NON-CUSTODIAL:** the interface never requests private keys, signs transactions, or submits payments. A user or authorized wallet must explicitly approve and sign any transaction.

### Current integration status — read before use

The repository's recorded Base deployment uses **MockUSDC**, not Circle's canonical Base USDC. The existing demo describes x402 as a mock handshake; a production x402 facilitator/resource-server flow is not configured. Accordingly, `generate_x402_payload` returns `x402_status: NOT_CONFIGURED_MOCK_ONLY`, no fabricated official x402 payload, and an unsigned direct ERC-20 transfer template to the designated receiver wallet. The tool name is retained for compatibility; it does not produce an x402 payload and is not ready to submit.

`check_lineage_status` is also an explicit placeholder: it does not verify W3C VC proofs or query a production indexer. No VC validity or routing priority is guaranteed.

### Run the MCP server

Requires Python 3.10+; no third-party Python dependencies:

```bash
python3 agent-interface/server.py
```

Configure it in your MCP client using the absolute path to `agent-interface/server.py`. See [AGENTS.md](./AGENTS.md) for exact tool schemas, environment variables, and safety requirements.


### Public MCP installation path (release pending)

The repository now defines a non-root OCI image and a versioned MCP Registry package descriptor. After the release workflow publishes the image and its GHCR visibility is set to **Public**, clients can launch the MCP stdio server without cloning the repository:

```bash
docker run --rm -i ghcr.io/modarresi1913/aionara-mcp:0.2.1
```

The image is advertised for MCP Registry version `0.2.1`. It is not yet released or listed. Follow [the release and publication checklist](./REGISTRY.md). This is still local stdio transport, not a public remote HTTP endpoint.
