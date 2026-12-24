# Publish AIONARA to the official MCP Registry

AIONARA's MCP server metadata is defined in [server.json](./server.json) using the official MCP Registry format.

## What this listing represents

- Server name: `io.github.modarresi1913/aionara-mgp`
- Transport: local MCP stdio, launched by the user's MCP client.
- Installation: manual setup from this public GitHub repository; no package or remote endpoint is currently published.
- Setup instructions: [agent-interface README](./README.md).

**Publication state: not yet published.** The descriptor is present in the repository, but AIONARA is not yet listed in the official MCP Registry.

The listing does **not** make the server remotely reachable. An agent still needs a local runtime and access to this repository. The three tools retain their documented limitations: lineage status is not verified, the legacy x402-named tool returns only an unsigned ERC-20 transfer template, and no signing or transaction submission occurs.

## Recommended publication path: GitHub Actions + OIDC

The repository includes [Publish AIONARA to MCP Registry](../.github/workflows/publish-mcp-registry.yml). After this PR is merged:

1. Open the repository's **Actions** tab.
2. Select **Publish AIONARA to MCP Registry**.
3. Choose **Run workflow** on the `main` branch.
4. Explicitly check the `confirm_publication` confirmation input and run the workflow.
5. Inspect the job result, then search for `io.github.modarresi1913/aionara-mgp` at [registry.modelcontextprotocol.io](https://registry.modelcontextprotocol.io/).

The workflow uses GitHub OIDC; no registry token or repository secret is required. It downloads a pinned `mcp-publisher` release and verifies its Sigstore bundle before execution. The publishing job alone receives `id-token: write`. Publication is never triggered by an ordinary push or pull request.

## Manual alternative

If preferred, install the official `mcp-publisher` CLI using the [MCP Registry documentation](https://modelcontextprotocol.io/registry), then run from the repository root:

```bash
mcp-publisher login github
mcp-publisher validate agent-interface/server.json
mcp-publisher publish agent-interface/server.json
```

The interactive login uses a browser/device authorization flow. Do not share device codes, access tokens, or credentials in chat.

## Status

- [x] Registry-format metadata committed to the repository.
- [x] GitHub namespace selected to match the repository owner.
- [x] Manual stdio setup and current limitations disclosed.
- [x] OIDC publication workflow prepared with pinned publisher and Sigstore verification.
- [ ] Official Registry validation run by the publisher.
- [ ] Publisher authentication and publication completed.
- [ ] Server listing independently confirmed in the official Registry.

Do not describe AIONARA as listed until the final step is independently confirmed.
