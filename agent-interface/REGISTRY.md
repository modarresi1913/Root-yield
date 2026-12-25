# AIONARA MCP Registry publication

The MCP descriptor is maintained in server.json. Version 0.4.0 advertises a
local stdio server with an optional contribution estimator, wallet-safe ritual
calldata preparation, and selected read-only ritual state views.

## Registry identity

- MCP server name: io.github.modarresi1913/aionara-mgp
- Descriptor version: 0.4.0
- OCI image: ghcr.io/modarresi1913/aionara-mcp:0.3.0
- Transport: MCP stdio inside a container.
- Tools: optional calculate_yield estimate, prepare_ritual_call, and read_ritual_state. The server never signs or broadcasts.

The descriptor and workflows are prepared in this repository. A successful CI
run is not an image release, and an image release is not an MCP Registry listing.
Do not claim Registry publication until independently verified. A fresh MGP v2 deployment is required before any live network use; historical addresses are incompatible.

## Release sequence

1. Merge the implementation only after all relevant checks pass.
2. Create and push the matching version tag v0.4.0.
3. Confirm the GHCR image is public and anonymously pullable.
4. Run the Publish AIONARA to MCP Registry workflow from main with explicit
   confirmation.
5. Search the official Registry for the exact namespace and verify version
   0.4.0 and the OCI image from a clean client.

## Transport boundary

This descriptor supports local stdio installation. It is not a public remote
HTTP endpoint and does not make the server remotely callable without a local
runtime.

## Safety and truthfulness

- The server exposes an optional illustrative contribution estimator, ritual call preparation, and selected read-only ritual state reads.
- It does not request private keys, sign, broadcast, or relay transactions.
- The historical Base deployment addresses are incompatible with MGP v2.
- MGP v2 has no fund distribution mechanism. Do not send real funds.
- The current MCP package is not yet confirmed published to the official Registry.

## Release checklist

- [x] Descriptor updated to ritual-aware local stdio version 0.4.0.
- [ ] All pull-request checks pass and implementation is merged.
- [ ] Version tag v0.3.0 builds the OCI image.
- [ ] GHCR package is public and anonymous pull is verified.
- [ ] Official MCP Registry publication succeeds.
- [ ] Registry listing and clean-machine installation are independently verified.
