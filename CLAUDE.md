# AI Vault — Instructions for Claude Code

## What is this vault
Centralized Obsidian knowledge base for all projects (work + personal).
Persistent memory across sessions: decisions, status, gaps, ideas, and context live here so agents can recover state without re-reading everything.

## Entry points
- `index.md` — vault map: projects, session logs without a project folder,
  permanent notes by topic, Bases views. Start here.
- `<project>/_moc.md` — per-project map of its notes. `/resume` reads it.
  Link it by path (`[[work/<project>/_moc|<project>]]`): every project's map
  has the same filename.
`/save` adds new notes to these maps. Add the line yourself when you create a
note outside `/save`.

## Top-level layout
- `work/` — company projects
- `personal/` — side projects, learning, experiments
- `permanent/` — consolidated atomic notes (cross-project)
- `recipes/` — proven, parameterized procedures for repeatable tasks (see Recipes)
- `inbox/` — raw captures to be processed later
- `fleeting/` — temporary scratch notes
- `templates/` — note templates
- `logs/` — global session logs
- `references/` — external material, links, docs
- `chats/code/` — imported Claude Code conversations
- `chats/web/` — imported Claude Web/App conversations
- `graphify/` — codebase knowledge graphs (one subfolder per project)
- `scripts/` — vault tooling (`lint-vault.py`)
- `hooks/` — Claude Code hooks (`vault_hook.py`), registered by the setup scripts
- `bases/` — Obsidian Bases views (`.base` files) over note frontmatter, for
  humans browsing the vault. They are YAML config, not notes: no frontmatter,
  no wikilinks. Views depend on the standard frontmatter keys below (`type`,
  `status`, `project`, `created`, `updated`); renaming a key breaks them.

## Project subfolder convention
Each project lives under `work/<project>/` or `personal/<project>/` with:
```
<project>/
  architecture/   # conventions, tech stack
    decisions/    # one note per decision: YYYY-MM-DD-NN-short-title.md
  pipeline/       # data flows, APIs, integrations
  data/           # schema, models, migrations
  features/       # planned, in-progress, shipped
  logs/           # session logs for this project
```

### Decisions
One note per decision, in `<project>/architecture/decisions/`, named
`YYYY-MM-DD-NN-short-title.md` (`NN` = order within the day, from `01`)
with `type: decision` (template:
`templates/decision-note.md`). `/save` writes them and `/resume` reads the
newest three by filename. A decision is never edited to say something else: a
new note replaces it, and the old one gets `status: archived` plus a
`Superseded by [[new-note]].` line. There is no per-project `decisions.md` log.

### Mapping a repo to its project
`/resume` and `/save` find the project folder by the repo's folder name
(`work/<name>/`, then `personal/<name>/`). When the repo is named differently,
or several repos share one project, list the repo folder names in the
frontmatter of `<project>/CLAUDE.md`:
```yaml
repos: [My.Project, my-project-site]
```
Project folders keep the repo's own name (`My.Project`, `Api`); the
kebab-case rule below applies to note filenames, not to project folders.

A repo with no project folder gets one on its first `/save`: `logs/`, `CLAUDE.md`
(with `repos:`) and `_moc.md`, under `work/` or `personal/`. The other subfolders
appear when a note needs them. `logs/` at the vault root only receives sessions
run outside any repo.

Empty top-level folders hold a `.gitkeep` so git keeps them. Leave it in place.

## Recipes
`recipes/` is flat: one file per task, `<system>-<verb>-<object>.md`, listed in
`recipes/_moc.md`. Search it before a repeatable or operational task (create a
VM, deploy, restart a server) and record or fix the recipe after it. Format and
workflow come from the `reuse:recipes` skill (repo `agent-skills`). Its plugin
`reuse` also brings the Stop hook that asks to record a recipe; the vault
registers no hook for it.
- Frontmatter: the standard keys with `type: concept` and tag `recipe`, plus
  `system`, `action`, `triggers`, `risk`, `verified`.
- `status: active` only after an end-to-end run that passed its checks,
  otherwise `draft`. Replaced recipes get `archived`.
- No secret values. A recipe never counts as approval for a risky step.
- Commit only the recipe files you wrote; never push (that is `/sync`).

## Zettelkasten Rules

### Note creation
- Use wikilinks: [[note-name]] (not markdown links)
- Mandatory YAML frontmatter on every note
- Filenames in kebab-case: `auth-flow.md`, not `Auth Flow.md`
- 1 concept per permanent note (atomicity)
- Minimum 2 wikilinks per note (dense linking)
- Cross-link between work and personal when relevant

### Standard frontmatter
```yaml
---
title: Note Name
tags: [project, topic]
created: YYYY-MM-DD
updated: YYYY-MM-DD
status: active | draft | archived | completed | permanent
type: permanent | fleeting | log | feature | decision | concept
project: <project-name>
area: work | personal
---
```

### Lint
`scripts/lint-vault.py` checks these rules (Python 3, standard library only):
```bash
python scripts/lint-vault.py            # whole vault
python scripts/lint-vault.py logs/      # only some notes
python scripts/lint-vault.py --strict   # warnings fail too
```
- Errors: missing frontmatter or required key (`title`, `tags`, `created`,
  `updated`, `status`, `type`), bad date, value outside the lists above, `area`
  not matching the `work/`/`personal/` folder, non-kebab-case filename, markdown
  link to a note, wikilink that resolves to no file.
- Warnings: fewer than 2 wikilinks, ambiguous wikilink, missing `project` or
  `area`, note missing from its `_moc.md` or `index.md`, orphan note (no other
  note links to it; `index.md`, `_moc.md`, `CLAUDE.md` and auto-logs are exempt).
- Not linted: `templates/`, `commands/`, `skill/`, `scripts/`, `bases/`,
  `hooks/`, `graphify/`, `chats/`, `mcp-server/`, root `README.md` and `CLAUDE.md`.
- `status: completed` is for session logs. `status: permanent` with
  `type: concept` is what `/save` writes for reusable insights.
- `.github/workflows/vault-lint.yml` runs it on every push to `main` and on
  pull requests. Run it before committing notes; fix errors, don't silence them.

### Never do
- Don't delete notes without asking
- Don't use markdown links for internal notes (use wikilinks)
- Don't create notes without frontmatter
- Don't change folder structure without documenting it
- Don't mix work and personal notes in the same file

## Session Commands
Custom commands (`/resume`, `/save`, `/memorize`, `/sync`) follow the
vault rules above. Their full instructions live in `~/.claude/commands/`.

`/save` and `/memorize` commit the files they wrote to this repo and never
push. `/sync` commits notes left uncommitted, pulls with rebase, and pushes.
Run `/sync` after `/save` and before switching machines.

## Hooks
`hooks/vault_hook.py` runs on two Claude Code events, in every project:
- **SessionStart** (startup, clear, compact): injects the project's `CLAUDE.md`,
  the "State for resume" and "Pending" sections of its last saved session log,
  and a pointer to `_moc.md`. It covers what `/resume` loads for the latest
  session; `/resume` is still the way to read older logs and decisions.
- **SessionEnd**: when a session with at least 2 prompts (or any file edit)
  ends without `/save`, writes `<logs>/YYYY-MM-DD-auto-<session>.md` tagged
  `auto-log`, with a `## Stats` section and the files edited. It holds no
  conversation text. `/resume` counts these stubs but does not read them as
  session logs; the lint skips its link, map and `project`/`area` rules for them.
Neither hook commits. `/sync` picks the stubs up. The vault is found from the
script's own location, so the hooks work without `VAULT_DIR`.
```bash
python hooks/vault_hook.py install     # register in ~/.claude/settings.json
python hooks/vault_hook.py uninstall   # remove
```
Project detection in the script mirrors the bash block in `commands/resume.md`
and `commands/save.md`. Change them together.

## Vault location (portable)
The vault path is **never hardcoded**. Slash commands (`/save`, `/resume`, `/memorize`) resolve it via:
```
vault=${VAULT_DIR:-$HOME/vault}
```
Set `VAULT_DIR` in your shell profile on each machine:
```bash
# Linux/macOS (~/.zshrc or ~/.bashrc)
export VAULT_DIR=/path/to/your/ai-vault

# Windows (PowerShell profile)
$env:VAULT_DIR = "C:\Users\you\path\to\ai-vault"
```
When unset, commands fall back to `~/vault`. Always use the env var — never hardcode a path.

## Agent guidance
When starting work on a project:
1. Read `<area>/<project>/architecture/` for stack and decisions
2. Check `<area>/<project>/features/` for current status and gaps
3. Scan `<area>/<project>/logs/` for recent session context
4. Update notes as decisions are made or status changes
5. Link new notes to existing ones — keep the graph dense