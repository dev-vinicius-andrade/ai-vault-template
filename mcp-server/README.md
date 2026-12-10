# AI Vault MCP Server

MCP server that exposes the Obsidian AI Vault as structured tools for any MCP
client (Claude Code, Claude Desktop, Cursor, etc.).

## Tools

| Tool | Description |
|------|-------------|
| `search_notes` | Search by text, project, tag, type, status or area |
| `read_note` | Read a note by relative path or wikilink target |
| `list_project` | List all notes in a project folder |
| `create_note` | Create a new note with proper frontmatter |
| `update_note` | Update body and/or frontmatter of an existing note |
| `lint_vault` | Run `scripts/lint-vault.py` against the vault |
| `resolve_link` | Resolve a `[[wikilink]]` target to file path(s) |
| `get_backlinks` | Find all notes linking to a given note |
| `search_recipes` | Search proven procedures in `recipes/` by system, status or text |
| `get_session_state` | Extract "State for resume" and "Pending" from latest session log |
| `list_templates` | List available note templates with placeholders |
| `create_note_from_template` | Create a note from a template with variable substitution |
| `graph_neighbors` | Traverse outbound/inbound wikilinks around a note (depth 1–3) |

## Resources

| URI | Description |
|-----|-------------|
| `vault://index` | The vault's `index.md` entry point |
| `vault://projects` | JSON list of all project folders with titles |
| `vault://recipes` | The recipes map (`recipes/_moc.md`) |
| `vault://templates` | JSON list of templates with their frontmatter keys |

## Setup

```bash
# From the vault root
cd mcp-server
python3 -m venv .venv
.venv/bin/pip install "mcp[cli]" pyyaml
```

## Running

### stdio (for Claude Code / Claude Desktop)

```bash
./mcp-server/.venv/bin/python ./mcp-server/server.py
```

### SSE (for HTTP clients)

```bash
./mcp-server/.venv/bin/python ./mcp-server/server.py --sse --port 8765
```

## Registering in Claude Code

Add to `~/.claude/settings.json` or `.claude/settings.json`:

```json
{
  "mcpServers": {
    "ai-vault": {
      "command": "/path/to/ai-vault/mcp-server/.venv/bin/python",
      "args": ["/path/to/ai-vault/mcp-server/server.py"],
      "env": {
        "VAULT_DIR": "/path/to/ai-vault"
      }
    }
  }
}
```

## Connecting to the MCP Server

The AI Vault MCP server is available via two transports: **stdio** (local process) and **SSE** (HTTP). Choose based on your client and deployment.

### Transport Endpoints

| Transport | URL / Command | Use Case |
|-----------|--------------|----------|
| stdio | `python server.py` | Local Claude Code, Claude Desktop |
| SSE | `http://localhost:8765/sse` | Remote clients, Cursor, custom apps |
| SSE (deployed) | `https://vault.example.com:8765/sse` | Remote deployment |

### Claude Code

Add to `~/.claude/settings.json` (global) or `.claude/settings.json` (project):

**Local (stdio):**
```json
{
  "mcpServers": {
    "ai-vault": {
      "command": "/path/to/ai-vault/mcp-server/.venv/bin/python",
      "args": ["/path/to/ai-vault/mcp-server/server.py"],
      "env": {
        "VAULT_DIR": "/path/to/ai-vault"
      }
    }
  }
}
```

**Remote (SSE):**
```json
{
  "mcpServers": {
    "ai-vault": {
      "url": "https://vault.example.com:8765/sse"
    }
  }
}
```

### Claude Desktop

Edit `~/Library/Application Support/Claude/claude_desktop_config.json` (macOS) or `%APPDATA%/Claude/claude_desktop_config.json` (Windows):

**Local (stdio):**
```json
{
  "mcpServers": {
    "ai-vault": {
      "command": "/path/to/ai-vault/mcp-server/.venv/bin/python",
      "args": ["/path/to/ai-vault/mcp-server/server.py"],
      "env": {
        "VAULT_DIR": "/path/to/ai-vault"
      }
    }
  }
}
```

**Remote (SSE):**
```json
{
  "mcpServers": {
    "ai-vault": {
      "url": "https://vault.example.com:8765/sse"
    }
  }
}
```

Restart Claude Desktop after editing. Verify in Settings → MCP Servers that `ai-vault` shows as connected with thirteen tools.

### Cursor

Open Cursor Settings → MCP → Add Server:

**Remote (SSE):**
- Name: `ai-vault`
- Type: SSE
- URL: `https://vault.example.com:8765/sse`

**Local (stdio):**
- Name: `ai-vault`
- Type: Command
- Command: `/path/to/ai-vault/mcp-server/.venv/bin/python`
- Args: `/path/to/ai-vault/mcp-server/server.py`
- Env: `VAULT_DIR=/path/to/ai-vault`

### VS Code (Copilot Chat / Cline / Continue)

Add to `.vscode/mcp.json` in your project root:

**Remote (SSE):**
```json
{
  "servers": {
    "ai-vault": {
      "type": "sse",
      "url": "https://vault.example.com:8765/sse"
    }
  }
}
```

**Local (stdio):**
```json
{
  "servers": {
    "ai-vault": {
      "type": "stdio",
      "command": "/path/to/ai-vault/mcp-server/.venv/bin/python",
      "args": ["/path/to/ai-vault/mcp-server/server.py"],
      "env": {
        "VAULT_DIR": "/path/to/ai-vault"
      }
    }
  }
}
```

### Generic MCP Client (Python / TypeScript)

**Python (mcp SDK):**
```python
from mcp import ClientSession
from mcp.client.sse import sse_client

async with sse_client("https://vault.example.com:8765/sse") as (read, write):
    async with ClientSession(read, write) as session:
        await session.initialize()
        tools = await session.list_tools()
        result = await session.call_tool("search_notes", {"query": "dotnet"})
        print(result)
```

**TypeScript (@modelcontextprotocol/sdk):**
```typescript
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { SSEClientTransport } from "@modelcontextprotocol/sdk/client/sse.js";

const transport = new SSEClientTransport(new URL("https://vault.example.com:8765/sse"));
const client = new Client({ name: "my-app", version: "1.0.0" });
await client.connect(transport);

const tools = await client.listTools();
const result = await client.callTool({ name: "search_notes", arguments: { query: "dotnet" } });
console.log(result);
```

### Docker (stdio for local MCP clients)

```bash
docker run -i --rm \
  -v /path/to/vault:/data/vault \
  -e VAULT_BACKEND=filesystem \
  registry.example.com/ai-vault:latest
```

Pipe this into any MCP client that supports stdio transport.

## REST API

All MCP tools are also available as REST endpoints at `/api/tools/{tool_name}` (POST with JSON body). OpenAPI docs are served at `/docs`. System endpoints (`/api/health`, `/api/sync`, `/api/sync/pull`, `/api/sync/push`, `/api/lint-rules`, `/api/config`) provide platform-level operations.

## Environment

- `VAULT_DIR` — path to the vault root. Defaults to the parent of `mcp-server/`.
- `VAULT_BACKEND` — storage backend: `filesystem` (default), `git`, or `s3`.
- `MCP_SSE_PORT` — SSE transport port (default: `8765`).
- `API_PORT` — REST API / Web UI port (default: `8000`).