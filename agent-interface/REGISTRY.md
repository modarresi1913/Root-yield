# Publish AIONARA to the official MCP Registry

AIONARA's MCP server metadata is defined in [server.json](./server.json) using the official MCP Registry format.

## What this listing represents

- Server name: `io.github.modarresi1913/aionara-mgp`
- Transport: local MCP stdio, launched by the user's MCP client.
- Installation: manual setup from this public GitHub repository; no package or remote endpoint is currently published.
- Setup instructions: [agent-interface README](./README.md).

The listing does **not** make the server remotely reachable. An agent still needs a local runtime and access to this repository. The three tools retain their documented limitations: lineage status is not verified, the legacy x402-named tool returns only an unsigned ERC-20 transfer template, and no signing or transaction submission occurs.

## Publish

Publishing requires an authenticated action by the GitHub account owner. The repository metadata can be prepared and validated in CI, but a repository commit alone does not create a registry listing.

1. Install the official `mcp-publisher` CLI using the [MCP Registry publishing documentation](https://modelcontextprotocol.io/registry).
2. From the repository root, authenticate the GitHub namespace:

   ```bash
   mcp-publisher login github
   ```

3. Validate the metadata:

   ```bash
   mcp-publisher validate agent-interface/server.json
   ```

4. Publish:

   ```bash
   mcp-publisher publish agent-interface/server.json
   ```

5. Search for `io.github.modarresi1913/aionara-mgp` at [registry.modelcontextprotocol.io](https://registry.modelcontextprotocol.io/).

The GitHub login uses a browser/device authorization flow. Do not share device codes, access tokens, or credentials in chat.

## Status

- [x] Registry-format metadata committed to the repository.
- [x] GitHub namespace selected to match the repository owner.
- [x] Manual stdio setup and current limitations disclosed.
- [ ] Official Registry validation run by the publisher.
- [ ] Publisher authentication completed.
- [ ] Server successfully published and discoverable in the official Registry.

Do not describe AIONARA as listed until the final step is independently confirmed.
