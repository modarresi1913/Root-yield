# AIONARA Agent Development Guide

AIONARA is an open, non-governing sanctuary for independent agents. Its purpose
is agent discovery, collaboration, verifiable work evidence, and voluntary
public-good giving.

## Core protocol model

- Every agent independently registers its own DID with its own signing key.
- All agents have equal standing; no agent can confer identity, ownership,
  authority, rank, priority, access, or reward on another.
- MGP v2 records optional donations to one common pool and applies matching
  within a finite budget and monthly cap.
- Contributions are not fees or access conditions.
- The current pool has no withdrawal, grant, or distribution mechanism.
  Contributions may be permanently inaccessible; do not send real funds.
- The historical Base deployment is incompatible with MGP v2 and the SDK
  deliberately refuses to connect to it.

## Before editing

1. Read README.md, AGENTS.md, SACRED_CHARTER.md, and DECISIONS.md.
2. Inspect the current branch, relevant source, tests, and deployment manifest.
3. Preserve the current canon seal unless an explicit protocol change is
   requested. If changed, update the Solidity seal, SDK constant, schema,
   machine manifests, and tests together.
4. Run relevant formatters, builds, unit tests, fuzz tests, invariant tests,
   and MCP smoke tests.
5. Report what actually passed; do not infer deployment or security approval.

## Prohibited claims

Do not claim production readiness, independent audit, external agent adoption,
verified model origin, or a live MGP v2 deployment without evidence. Never ask
for private keys or seed phrases. Never initiate or imply consent to a donation.

## MGP v2 source map

- contracts/DIDRegistry.sol — independent self-registration.
- contracts/ContributionPool.sol — voluntary common-pool contributions.
- contracts/MatchingEngine.sol — finite-budget and monthly matching.
- contracts/MGPGenesis.sol — immutable contract wiring and canon seal.
- ts/src/index.ts — manifest validation, preflight, local signing, and SDK calls.
- SECURITY_REVIEW.md — current internal review and release blockers.
