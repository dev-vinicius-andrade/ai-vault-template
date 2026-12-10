---
name: ai-vault
description: >-
  Persistent Obsidian memory for all projects with work/personal separation.
  Use this skill whenever starting, pausing, or ending a work session on any
  project to load prior context (/resume), save decisions and status (/save),
  pin mid-session insights (/memorize), or commit, pull and push the vault
  repo (/sync). Also use when the user mentions
  "vault", "persistent memory", "project status", "session log", "what did we
  do last time", "save my progress", or "remember this decision". Triggers on
  any project directory — auto-detects the project from the git root and
  resolves the vault path via $VAULT_DIR. Replaces manual slash commands with
  a single installable skill that travels with the vault repo.
---

# AI Vault — Persistent Project Memory

This skill gives Claude Code durable memory across sessions using an Obsidian
vault. It replaces the need for manually installed slash commands: just install
this skill once per machine and every project automatically gets `/resume`,
`/save`, and `/memorize` behavior.

## Vault location

The vault path is **never hardcoded**. Resolve it with:

```bash
vault=${VAULT_DIR:-$HOME/vault}
```

If `$VAULT_DIR` is unset and `~/vault` doesn't exist, tell the user to set
`VAULT_DIR` in their shell profile or run `setup.sh` / `setup.ps1` from the
vault repo root. Never guess or hardcode a path.

## Project detection

Run this block once at the start of any vault operation:

```bash
setopt nullglob 2>/dev/null  # zsh aborts on unmatched globs; no-op in bash
vault=$VAULT_DIR
# Windows: a session started before VAULT_DIR was set doesn't inherit it; read the user-level value
[ -z "$vault" ] && command -v powershell.exe >/dev/null 2>&1 && vault=$(powershell.exe -NoProfile -Command "[Environment]::GetEnvironmentVariable('VAULT_DIR','User')" 2>/dev/null | tr -d '\r')
vault=${vault:-$HOME/vault}
command -v cygpath >/dev/null 2>&1 && vault=$(cygpath -u "$vault")
root=$(git rev-parse --show-toplevel 2>/dev/null); root=${root:-$PWD}
project=$(basename "$root"); area=""; pdir=""
for a in work personal; do
  if [ -z "$pdir" ] && [ -d "$vault/$a/$project" ]; then area=$a; pdir="$vault/$a/$project"; fi
done
if [ -z "$pdir" ]; then  # no folder with the repo's name: look for it in a project's `repos:` frontmatter
  for f in "$vault"/work/*/CLAUDE.md "$vault"/personal/*/CLAUDE.md; do
    [ -f "$f" ] || continue
    if awk -v p="$project" 'tolower($0) ~ /^repos:/ { sub(/^[^:]*:[ \t]*/, ""); gsub(/[\[\]"\047\r]/, ""); n = split($0, a, ","); for (i = 1; i <= n; i++) { gsub(/^[ \t]+|[ \t]+$/, "", a[i]); if (tolower(a[i]) == tolower(p)) hit = 1 } } END { exit !hit }' "$f"; then
      pdir=$(dirname "$f"); area=$(basename "$(dirname "$pdir")"); project=$(basename "$pdir"); break
    fi
  done
fi
if [ -z "$pdir" ] && [ -d "$vault/$project" ] && [ ! "$root" -ef "$vault" ]; then pdir="$vault/$project"; fi  # legacy: project at the vault root
logs="${pdir:+$pdir/logs}"; logs="${logs:-$vault/logs}"
[ -d "$vault" ] || echo "WARNING: vault not found at $vault (set VAULT_DIR)"
echo "vault=$vault project=$project area=${area:-NONE} project_dir=${pdir:-NONE} logs=$logs"
```

- `area` is `work`, `personal`, or empty (no project folder yet).
- A repo whose folder name differs from the vault project is matched through
  `repos: [name, ...]` in the frontmatter of that project's `CLAUDE.md`;
  `project` is then the vault project's name.
- This block is identical in `commands/resume.md` and `commands/save.md`.
  Change all three together.
- `project_dir=NONE` inside a git repo: `/save` creates `<vault>/<area>/<project>/`
  (`logs/`, `CLAUDE.md` with `repos:`, `_moc.md`) before writing, with `work` for an
  employer's or client's repo and `personal` otherwise, and adds it to `index.md`.
  A repo that is part of an existing project is added to that project's `repos:`
  instead. Outside a git repo no folder is created: the log goes to `<vault>/logs/`
  and still carries `project:` and `area:`. `/resume` never creates a folder.

## Commands

### /resume — Load context from previous sessions

1. Run the project detection block above.
2. Read `<vault>/CLAUDE.md` for global rules.
3. Read `<project_dir>/CLAUDE.md` if it exists (project memory + `## Permanent facts`).
4. List logs in `<logs>` newest-first. Separate **rich** logs (written by `/save`)
   from **automatic** stubs (tagged `auto-log`). Read the last 3 rich logs.
   From automatic logs newer than the last rich one, read only frontmatter +
   `## Stats` and summarize in one line.
5. Read the 3 most recent decisions: one file each in
   `<project_dir>/architecture/decisions/`, named `YYYY-MM-DD-NN-short-title.md`
   (the last names in `ls` order are the newest). Skip `status: archived` ones.
6. A pending item is a snapshot of the past. A deadline quoted in memory counts
   as pending only if the date hasn't passed.
7. Present a compact summary: vault path, last session date + what was done,
   recent decisions, pending tasks, state for resume, active context. End with:
   "Context loaded. What are we working on today?"

Variants: `/resume 5` (last 5 logs), `/resume batch` (search across logs),
`/resume 5 auth` (last 5 + search "auth").

### /save — Save session and consolidate memory

Run the three phases in order. Phase 2 only writes when there is durable knowledge.

#### Phase 1: Session log (always)

1. Read `<vault>/CLAUDE.md` before writing. Review the whole conversation.
2. Create `<logs>/YYYY-MM-DD-short-description.md` (kebab-case, no accents).
   Never overwrite: if the name exists, add `HHMM` after the date. Frontmatter:
   ```yaml
   ---
   title: "Descriptive session title"
   tags: [session-log, <project>]
   created: YYYY-MM-DD
   updated: YYYY-MM-DD
   status: completed
   type: log
   project: <project>
   area: <area>
   ---
   ```
3. Sections: `## What was done`, `## Decisions made`, `## Pending`,
   `## State for resume` (task, branch, acceptance criteria, tests, blockers,
   exact next action), `## Files modified`, `## Notes created or updated`.
4. Follow `<vault>/CLAUDE.md` rules: at least 2 wikilinks, complete frontmatter.
5. Never include raw conversation logs.

#### Phase 2: Memory consolidation (conditional)

**2.1 Identify candidates.** A candidate meets at least one criterion:
- Technical/architectural decision with rationale
- Reusable insight: pattern, pitfall, non-obvious bug root cause, tool behavior
- Project convention created or changed
- Durable project fact: schema, structure, pipeline, known bug with cause
- Correction of something already memorized

Not candidates: progress/tasks (already in log), investigations without
conclusion, implementation details that don't generalize, items already
memorized with no change. If none, skip to 2.5.

**2.2 Check for duplicates.** For each candidate, grep existing notes in
`permanent/`, `<project_dir>/architecture/decisions/`, and relevant
subfolders. Update existing notes instead of creating duplicates. If the session
contradicts an existing note, update it and record the change.

**2.3 Write by destination:**
- **Project decision:** one note per decision, at
  `<project_dir>/architecture/decisions/YYYY-MM-DD-NN-short-title.md`, following
  `<vault>/templates/decision-note.md`: frontmatter with `type: decision`,
  `status: active`, `project`, `area`, then `## Context`, `## Alternatives`,
  `## Decision`, `## Rationale`, `## Related` (≥2 wikilinks). Never rewrite a
  decision to change it: write a new note, set the old one's
  `status: archived` and add `Superseded by [[new-note]].` under its title.
  Without a project folder: decision stays in the log only.
- **Reusable insight:** create `<vault>/permanent/<kebab-case>.md` with full
  frontmatter, 1 concept, ≥2 wikilinks. Append a pointer line to
  `## Permanent facts` in `<project_dir>/CLAUDE.md`.
- **Durable project fact:** update matching note under `<project_dir>/` or
  append to `## Permanent facts`. Never write secrets.
- **Project convention:** PROPOSE the line for the project's `CLAUDE.md`
  `## Conventions` section and ask for confirmation before writing. Record the
  proposal under `## Pending` in the log so it isn't lost.

`## Permanent facts` lives in `<project_dir>/CLAUDE.md`. Create the section/file
only when a line is written. Auto-archive: if the file exceeds 300 lines, move
oldest sections to `<project_dir>/architecture/claude-archive.md`.

**2.4 Link.** Add [[wikilinks]] to every note created/updated in the session log.
Keep the maps current, one line per new note, never a duplicate: a note created
under `<project_dir>/` goes into the matching section of `<project_dir>/_moc.md`
(skip if the project has none); a new permanent note goes under `## Permanent
notes` in `<vault>/index.md` and in the project's `_moc.md`; with no project
folder, the session log goes under "Session logs without a project folder" in
`<vault>/index.md`. Link project maps by path (`[[work/<project>/_moc|<project>]]`),
because every map is named `_moc.md`.

**2.5 Report.** Always finish with:
```
Session log: <path>
Memory:
- created: <path> (reason)
- updated: <path> (reason)
```
or `Memory: nothing to consolidate this session`. Run Phase 3 before the report
and add a last line: `Commit: <short hash> (N files), not pushed. Run /sync to
push.` or `Commit: none (<reason>)`.

#### Phase 3: Commit to the vault repo (always, before the report)

Other sessions write to the same vault folder, so commit only the paths this
`/save` wrote (the session log plus every note created or updated):

```bash
git -C "<vault>" add -- <path1> <path2> ...
git -C "<vault>" commit -q -m "<message>" -- <path1> <path2> ...
```

- Message: `Add session log: <project>, <short description>`, or
  `Save <project> session: <short description>` when memory was consolidated.
  No attribution lines.
- Never `git add -A` or `git commit -a`. Never push, pull, rebase or amend here.
- Vault not a git repo: skip. `index.lock` error: retry once, then report
  `Commit: none (index locked, run /sync later)`.

### /memorize — Pin insight mid-session

Same as Phase 2 of `/save`, but without creating a session log. Use when the
user wants to persist something now rather than waiting until session end.
Commit the files written as in Phase 3, message `Memorize: <short description>`.
If nothing qualifies, end with: `Memory: nothing new to memorize.`

### /sync — Sync the vault with its remote

Commits notes that sessions left uncommitted, pulls, and pushes. `/save` never
pushes; this does. Stop when the vault is not a git repo, has no remote, or is
mid-rebase or mid-merge.

1. `git -C "<vault>" fetch -q` and `status -sb`: note ahead/behind and changes.
2. Commit pending notes: scan changed and untracked files for secrets first
   (tokens, private keys, `password=` style values) and stop on a real one;
   leave out non-note files; stage by path; commit as `Add session logs: ...`,
   `Add permanent notes: ...` or `Sync vault notes (N files)`.
3. If behind: `git -C "<vault>" pull --rebase --autostash`. Conflicts in
   append-only lists (`## Permanent facts`, map sections): keep both sides.
   Anything else: `rebase --abort`, report, stop.
4. If ahead: `git -C "<vault>" push`. Never force-push.
5. Report committed, pulled, pushed, left out, and the final `status -sb`.

Variants: `/sync status` (look only), `/sync pull` (no commit, no push).

### /import-chat — Import chat context for cross-agent handoff

Extracts structured context from Claude Code transcripts or claude.ai exports
into Obsidian notes under `chats/code/` or `chats/web/`, linked into the vault
graph. Designed for agent-to-agent context transfer: when work started in one
session needs to continue in another, the imported note provides user prompts,
key insights, tools used, and files touched — enough for a new agent to pick up
without re-reading raw transcripts.

#### Claude Code sessions

```bash
python <vault>/scripts/import-chat.py code --list          # list recent sessions
python <vault>/scripts/import-chat.py code                 # import most recent
python <vault>/scripts/import-chat.py code -s <session-id> # import specific session
python <vault>/scripts/import-chat.py code -p <project>    # override project name
```

Sessions are read from `~/.claude/projects/*/`. The script extracts:
- AI-generated title and last user prompt
- All user prompts (last 10)
- Key insights (decision patterns from assistant text)
- Tools used and files touched (Read/Write/Edit paths only)
- Project detection via git root → vault folder matching

Output: `chats/code/<project>/YYYY-MM-DD-kebab-title.md` with full frontmatter,
linked into `index.md` (under `## Imported chats`) and the project's `_moc.md`
(under `## Chat imports`).

#### Claude Web/App exports

```bash
python <vault>/scripts/import-chat.py web <export-file.json|export-file.md>
```

Accepts JSON or markdown exports from claude.ai. Parses messages by role,
extracts user prompts and assistant summaries. Output goes to
`chats/web/<project>/` with the same graph linking.

#### After importing

Commit the new note and updated maps:
```bash
git -C "<vault>" add -- chats/ index.md <area>/<project>/_moc.md
git -C "<vault>" commit -m "Import chat: <title>"
```

Or run `/sync` to batch-commit with other pending notes.

### /export-chat — Export vault context for agent handoff

Generates a portable context file from an imported chat note, designed to be
pasted, attached, or loaded into a new agent session so it can pick up where
the previous one left off.

```bash
python <vault>/scripts/import-chat.py export <note-path-or-name> -f brief   # default
python <vault>/scripts/import-chat.py export <note-path-or-name> -f jsonl
python <vault>/scripts/import-chat.py export <partial-name>                # fuzzy match under chats/
python <vault>/scripts/import-chat.py export <note> -o /path/to/output     # custom output path
```

#### Formats

- **brief** (default): A single portable markdown file with project metadata,
  user prompts, key insights, tools used, and files touched. No frontmatter,
  no wikilinks — safe to paste into any agent, attach to a ticket, or share
  in Slack. Filename: `<original>-brief.md`.
- **jsonl**: A minimal Claude Code-compatible JSONL transcript with synthetic
  `user` and `assistant` messages reconstructed from the note's sections. Can
  be dropped into `~/.claude/projects/<encoded-cwd>/` so a new session sees it
  as prior conversation history. Filename: `<original>.jsonl`.

#### Finding notes

Pass a full path (`chats/code/project/2026-11-16-title.md`) or a partial
filename (`vault-and-skills`). The script searches `chats/` recursively and
uses the newest match.

## Zettelkasten conventions

These apply to all notes written by this skill:
- Wikilinks (`[[note-name]]`), not markdown links
- Mandatory YAML frontmatter on every note
- Kebab-case filenames
- 1 concept per permanent note (atomicity)
- Minimum 2 wikilinks per note
- Cross-link between work and personal when relevant
- Never delete notes without asking
- Never mix work and personal notes in the same file

See `<vault>/CLAUDE.md` and `<vault>/templates/` for the full spec and templates.