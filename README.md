<div align="center">

If you support my work and want to keep me motivated to continue developing useful open source tools, consider leaving a [GitHub star](https://github.com/dev-vinicius-andrade/ai-vault-template/stargazers). ⭐ And if you really think it is worth it, support me by [buying me a coffee](https://buymeacoffee.com/andradev.io). ☕

<a href="https://buymeacoffee.com/andradev.io"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me A Coffee" height="48"></a>

</div>

# AI Vault

Centralized Obsidian knowledge base for persistent project memory across AI agent sessions.

## Structure

| Folder | Purpose |
|--------|---------|
| `work/` | Company projects |
| `personal/` | Side projects, learning, experiments |
| `permanent/` | Cross-project atomic notes |
| `inbox/` | Raw captures to process later |
| `fleeting/` | Temporary scratch notes |
| `templates/` | Note templates (Obsidian core plugin) |
| `logs/` | Global session logs |
| `references/` | External material, links, docs |
| `chats/code/` | Imported Claude Code conversations |
| `chats/web/` | Imported Claude Web/App conversations |
| `graphify/` | Codebase knowledge graphs |
| `scripts/` | Vault tooling: `lint-vault.py` checks notes against the rules in `CLAUDE.md` |
| `hooks/` | Claude Code SessionStart and SessionEnd hooks: inject project memory, write auto-log stubs |
| `bases/` | Obsidian Bases views: all notes, session logs, features and decisions, permanent notes |

## Project folders

Each project lives under `work/<project>/` or `personal/<project>/` with subfolders:
- `architecture/` — stack, decisions, conventions
- `pipeline/` — data flows, APIs, integrations
- `data/` — schema, models, migrations
- `features/` — planned, in-progress, shipped
- `logs/` — session logs for this project

## Templates

Available in `templates/`:
- `permanent-note.md` — atomic cross-project note
- `project-status.md` — current state, gaps, next steps
- `session-log.md` — per-session record
- `feature-note.md` — feature spec with acceptance criteria
- `decision-note.md` — architectural/design decision record
- `architecture-note.md` — tech stack and system overview

## Setup (per machine)

Clone this repo wherever you want on each machine.

### Recommended: Install as a Claude Code skill

The `skill/` folder contains a self-contained Claude Code skill that bundles
`/resume`, `/save`, `/memorize`, and `/sync` with vault detection logic. Install it once
and every project automatically gets persistent memory — no manual command
copying or global CLAUDE.md editing needed.

```bash
# From any directory, after cloning:
claude skill add /path/to/ai-vault/skill
```

Then set `VAULT_DIR` in your shell profile:
```bash
# Linux/macOS (~/.zshrc or ~/.bashrc)
export VAULT_DIR=/path/to/ai-vault

# Windows (PowerShell profile or user env vars)
$env:VAULT_DIR = "C:\path\to\ai-vault"
```

### Alternative: Setup scripts (legacy)

If you prefer standalone slash commands over a skill, run the setup script:

- **Linux/macOS:** `./setup.sh && source ~/.zshrc`
- **Windows:** `.\setup.ps1` then restart terminal

Both scripts are idempotent and install the same commands from `commands/`.

When `VAULT_DIR` is unset, the skill and commands fall back to `~/vault`. Never hardcode a vault path.

### Obsidian plugins

Small community plugins are committed under `.obsidian/plugins/`. Large ones are gitignored, and the committed
**Vault Bootstrap** plugin (`.obsidian/plugins/vault-bootstrap/`) installs them each time the vault opens. Any
listed plugin whose files are missing, or whose version differs, is downloaded from its GitHub release and turned
on if `community-plugins.json` enables it.

- **Requirements:** community plugins must be turned on (Restricted mode off) and the machine needs network access.
  A download failure shows a notice and is retried on the next open.
- **Add a large plugin:**
  1. Add `{ "id", "repo": "owner/name", "version": "<release tag>" }` to `vault-bootstrap/plugins.json`.
  2. Ignore its folder in `.gitignore`, keeping `data.json`.
  3. Enable it in Obsidian as usual.
- **Upgrade a large plugin:** bump `version` in `plugins.json`.

## Rules

See `CLAUDE.md` for agent instructions and Zettelkasten conventions.