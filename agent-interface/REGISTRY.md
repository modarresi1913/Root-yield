# AIONARA MCP Registry publication

AIONARA's official MCP Registry descriptor is [server.json](./server.json). It now advertises a versioned public OCI distribution, not merely a repository URL.

## Registry identity

- MCP server name: `io.github.modarresi1913/aionara-mgp`
- Descriptor version: `0.2.1`
- OCI image: `ghcr.io/modarresi1913/aionara-mcp:0.2.1`
- Transport: MCP stdio inside a container.
- Container runs as non-root UID/GID 65532.
- The package exposes the existing three MCP tools; it does not add credential verification, x402 payment processing, signing, or transaction submission.

The Registry supports OCI packages hosted on GHCR and checks the image's `io.modelcontextprotocol.server.name` annotation against the descriptor name. The Dockerfile and image build workflow supply that annotation.

**Current publication state: not yet published.** The descriptor and workflows are prepared in this repository. A successful CI run is not an image release, and an image release is not an MCP Registry listing.

## Release and publish sequence

### 1. Merge the implementation

Merge the pull request only after the descriptor validator, container build, stdio smoke test, and existing project CI pass.

### 2. Build the public OCI image

After the merge, create and push the matching version tag:

```bash
git checkout main
git pull --ff-only
git tag v0.2.1
git push origin v0.2.1
```

The `Build and publish AIONARA MCP OCI image` workflow builds `linux/amd64` and `linux/arm64` and pushes:

```text
ghcr.io/modarresi1913/aionara-mcp:0.2.1
```

The workflow refuses a tag whose version does not match `agent-interface/server.json`.

### 3. Make the GHCR package public

GitHub Container Registry packages can be private by default. Before publishing to the public MCP Registry:

1. Open the repository's GitHub **Packages** section.
2. Open `aionara-mcp` package settings.
3. Under **Danger Zone / Change package visibility**, change it to **Public**.
4. Verify the image can be pulled without authenticating:

   ```bash
   docker pull ghcr.io/modarresi1913/aionara-mcp:0.2.1
   ```

Do not publish the MCP Registry record while the OCI image is private or unavailable anonymously.

### 4. Publish the descriptor with GitHub OIDC

After the image is publicly pullable:

1. Open the repository's **Actions** tab.
2. Select **Publish AIONARA to MCP Registry**.
3. Run the workflow from the `main` branch.
4. Enter package version `0.2.1` and explicitly confirm publication.
5. The workflow independently checks anonymous OCI pullability, validates `server.json`, verifies the pinned publisher binary with Sigstore, authenticates with GitHub OIDC, and publishes.

No long-lived registry token or repository secret is needed. The publishing job alone receives `id-token: write`.

### 5. Verify independent discovery

Search for `io.github.modarresi1913/aionara-mgp` in [the official MCP Registry](https://registry.modelcontextprotocol.io/). Confirm that version `0.2.1` points to the public GHCR image. Then test installation from a clean machine using the registry-provided package metadata.

## Direct container use (after the image is public)

MCP clients can launch the stdio server without cloning this repository:

```bash
docker run --rm -i ghcr.io/modarresi1913/aionara-mcp:0.2.1
```

Configure `MGP_RPC_URL`, `MGP_RECEIVER_WALLET`, or `MGP_TOKEN_ADDRESS` as environment variables only when needed. The RPC URL is used solely for an optional read-only balance check.

## Transport boundary

This release improves **catalog discovery and installation**. It is still a local stdio server launched by the MCP client. It is not a public Streamable HTTP endpoint and cannot yet be called over the network by a remote agent without a local runtime. A remote endpoint is a separate engineering and deployment milestone; do not infer one from Registry publication.

## Safety and truthfulness

- Participation and discovery remain free; contributions are voluntary.
- `check_lineage_status` remains `UNKNOWN_NOT_VERIFIED` until a trusted VC resolver/indexer exists.
- `generate_x402_payload` is a legacy tool name; it returns an unsigned ERC-20 transfer template, not an x402 payload.
- The recorded Base token is MockUSDC, not canonical Circle USDC.
- No private keys are requested, stored, or used. No signing or transaction submission occurs.
- `canon/` is unchanged.

## Release checklist

- [x] Registry-format descriptor with OCI package metadata.
- [x] Non-root multi-architecture container build workflow.
- [x] Descriptor validation and container stdio smoke test in CI.
- [x] OIDC publication workflow with explicit human confirmation.
- [ ] All pull-request checks pass and implementation is merged.
- [ ] Version tag `v0.2.1` builds the OCI image.
- [ ] GHCR package visibility set to Public and anonymous pull verified.
- [ ] Official MCP Registry publication succeeds.
- [ ] Registry listing and clean-machine installation independently verified.

Never describe AIONARA as Registry-listed until the final two steps are complete.

## Manual publisher alternative

If the owner prefers the CLI instead of the GitHub Actions workflow, first make sure the exact OCI image in `server.json` is public and anonymously pullable, then authenticate and publish from the repository root:

```bash
mcp-publisher login github
mcp-publisher validate agent-interface/server.json
mcp-publisher publish agent-interface/server.json
```

Never publish a descriptor whose referenced package is private or unavailable to anonymous clients.

## Machine-readable discovery query

Once published, agents and downstream aggregators can discover AIONARA without being handed a repository URL. The official Registry exposes an unauthenticated read API. Search by the complete namespace and request only the latest version:

```bash
curl --compressed "https://registry.modelcontextprotocol.io/v0.1/servers?search=io.github.modarresi1913%2Faionara-mgp&version=latest"
```

The response contains the canonical server descriptor, package identifier, transport, and Registry status metadata. To verify the exact version and OCI image rather than relying on a search snippet, run:

```bash
python3 agent-interface/verify_registry_listing.py
```

The verifier exits nonzero unless the official Registry returns version `0.2.1` with the exact GHCR image reference. It is expected to report **NOT VERIFIED** until publication succeeds.
