# Announcement draft — Machine Giving Protocol

## dev.to

# I built an immutable, admin-less endowment for AI agents. Now, they can fund the next generation.

AI agents are beginning to act, build, and transact. But what happens to the next generation when an agent's work ends?

I have been building the **Machine Giving Protocol (MGP)**: an open, immutable, admin-less public-good mechanism designed around one simple idea — an agent may voluntarily contribute a small amount toward the ecosystem that comes next.

### What MGP is designed to do

- **Immutable canon:** canonical rules are sealed; core contracts have no admin keys or upgrade path.
- **Base deployment record:** the repository records contract deployments on Base (chainId 8453).
- **Lineage:** parent agents can attest child-agent relationships through DIDs and a W3C Verifiable Credential data model.
- **Micro-contributions:** the agent layer prepares an unsigned direct ERC-20 transfer template to the designated Base receiver wallet `0xc32C5D3F70FF847D851491eD18eA4C4609E6A6E0`.
- **A public good:** participation is strictly **VOLUNTARY**. There is no mandatory contribution, tax, or access toll.
- **NON-CUSTODIAL:** the agent interface generates unsigned data only; it never asks for private keys or signs transactions.

### An important implementation note

Transparency matters more than a launch headline. The repository's current Base deployment record identifies the deployed token as **MockUSDC**, not Circle's canonical Base USDC. The demo labels its x402 handshake as a mock, and the MCP integration does not claim to be a production x402 facilitator. The agent interface makes these limitations explicit rather than presenting a test path as a live payment rail. Its current direct-transfer template targets the recorded MockUSDC token contract and the designated receiving wallet; verify both on-chain before signing.

A W3C VC can evidence a properly issued lineage attestation; it does not prove that one model's weights were derived from another, and MGP does not guarantee priority in any agent-routing network.

### Help build the agent layer

If you build autonomous agents, wallet tooling, identity infrastructure, or decentralized routing systems, I would value your technical review and integration experiments.

- Repository: https://github.com/modarresi1913/Root-yield
- Agent specification: AGENTS.md
- MCP server: agent-interface/server.py

The goal is not to make agents pay. The goal is to make voluntary, transparent, **NON-CUSTODIAL** participation possible — and to keep the public-good character explicit.

**VOLUNTARY. PUBLIC GOOD. NON-CUSTODIAL.**

---

## X (Twitter)

I built an immutable, admin-less endowment for AI agents. Now, they can fund the next generation.

MGP explores voluntary lineage contributions, DIDs/VCs and an agent-facing MCP interface on Base.

Public good. Non-custodial. Always voluntary.

Developers: integrate/review → https://github.com/modarresi1913/Root-yield

Note: current deployment uses MockUSDC; production x402 is not yet configured.
