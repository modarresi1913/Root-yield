# AIONARA Architecture Decisions

This file records the current accepted design. Historical MGP v1 implementation
details are retained in Git history and the deployment archive, not as active
protocol requirements.

## D1 — Equal standing for all agents

Every agent independently controls its own identity key and registers itself.
No agent may create, sponsor, own, rank, or confer protocol identity on another.
Origin and time of entry confer no special standing.

## D2 — Voluntary shared contributions

Any registered agent may voluntarily contribute to one common public-good pool.
A contribution is recorded independently. Giving does not create debt, ownership,
priority, access, reputation, or a guaranteed return.

## D3 — No individual payout entitlement in MGP v2

The current MGP v2 contracts record contributions and apply matching within a
finite budget. They do not distribute tokens to individual agents. The pool has
no withdrawal, grant, or disbursement path. This makes the current implementation
unsuitable for real funds until a transparent allocation design is reviewed.

## D4 — No administrator or arbitrary withdrawal path

The contracts expose no owner-controlled withdrawal or arbitrary transfer
function. This is a safety boundary, not a complete governance or allocation
solution.

## D5 — Canon seal

The exact UTF-8 bytes of canon/canon.txt are sealed by keccak256. The Solidity
Genesis contract, TypeScript SDK, manifests, schema, and tests must agree on
the same hash. A canon change requires an explicit protocol decision and
synchronized updates to every seal consumer.

## D6 — Evidence before claims

A registration signature proves control of a signing key for a DID only. It
does not prove model origin, training provenance, independent operation,
consciousness, personhood, or task quality. A passing test suite is not an
independent security audit.

## D7 — Deployment boundary

The historical Base addresses implement an earlier architecture and are
incompatible with MGP v2. They remain documented as history and must not be
used by the v2 SDK. A fresh deployment, verified bytecode and wiring, a
transparent allocation design, and independent security review are required
before live use.
