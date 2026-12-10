# /save — Save the Session and Consolidate Memory

Saves the session to the vault and automatically consolidates durable decisions, insights and conventions. Use it when you finish or pause work.

Run the three phases in order. Phase 2 only writes when there is durable knowledge. When in doubt, don't write: the session log already preserves the context, and the user can pin something later with /memorize.

## Vault detection (same rule as /resume)
Run this block (one Bash call) and use the printed `vault=` as `<vault>`, `project=` as `<project>`, `project_dir=` as `<project_dir>` and `logs=` as the log folder:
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
- The vault is `$VAULT_DIR` (default `~/vault`). The project is the basename of the git top-level folder, or of the current directory outside git.
- The project folder is `<vault>/work/<project>/` or `<vault>/personal/<project>/` (`area=` says which). A repo whose folder name differs from the vault project is matched through `repos: [name, ...]` in the frontmatter of that project's `CLAUDE.md`; `project=` is then the vault project's name.
- `project_dir=NONE` inside a git repo: the repo has no project folder yet. Give it one before Phase 1, so the log and the memory land in it:
  1. If the repo is clearly a part of a project that already has a folder (another repo of the same product), don't create anything: add the repo's folder name to `repos:` in that project's `CLAUDE.md` and use that folder.
  2. Otherwise pick the area: `work` when the repo belongs to an employer or a client (its remote, path or content says so), `personal` otherwise. Say in the report which area was chosen and why, so a wrong guess gets corrected.
  3. Create `<vault>/<area>/<project>/` with `logs/` and two files, shaped like the ones of an existing project (`ls <vault>/personal/*/CLAUDE.md`):
     - `CLAUDE.md`: frontmatter (`title`, `tags: [<project>, project]`, `created`, `updated`, `status: active`, `type: permanent`, `project`, `repos: [<repo folder name>]`, `area`), a one-paragraph description of the project, a line linking the map by path and `[[index]]`, then `## Permanent facts`.
     - `_moc.md`: the same frontmatter without `repos:` and with tags `[<project>, moc]`, the description, then `## Session logs` (newest first) and `## Permanent notes from this project`.
  4. Add the project under `## Projects` in `<vault>/index.md`.
  From here on `<project_dir>` is that folder, `<logs>` is its `logs/` and `<area>` the chosen area. Other subfolders (`architecture/`, `features/`, ...) are created when a note needs them.
- `project_dir=NONE` outside a git repo (home, a temp or settings folder): don't create a folder named after the directory. When the work belongs to an existing project, write to that project's folder. Otherwise the log goes to `<vault>/logs/`, decisions stay in the log only, and the frontmatter still carries `project:` (the subject of the session) and `area:` (judged as in step 2).

## Phase 1: Session log (always)

1. Read `<vault>/CLAUDE.md` before writing. Review the whole conversation of this session.
2. Create `<logs>/YYYY-MM-DD-short-description.md` (kebab-case, no accents). Never overwrite an existing log: if the name already exists, add `HHMM` after the date. Frontmatter (`project:` is the detected project and `area:` its area; never leave either line out):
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
3. Sections:
   - `## What was done`
   - `## Decisions made` (if none, "No new decisions.")
   - `## Pending`
   - `## State for resume`: task (or `none`), branch, pending acceptance criteria, tests run and result, blockers, exact next action
   - `## Files modified` (`path` — what changed)
   - `## Notes created or updated` (filled at the end of Phase 2)
4. Follow the rules in `<vault>/CLAUDE.md`: at least 2 wikilinks, complete frontmatter.
5. Never include the raw log of the whole conversation. If an existing vault note became outdated and is not handled in Phase 2, tell the user.

## Phase 2: Memory consolidation (conditional)

### 2.1 Identify candidates

Review the whole session. A candidate must meet at least one criterion:

- Technical or architectural decision with a rationale (alternatives were considered)
- Insight reusable outside this project: pattern, pitfall, non-obvious bug root cause, discovered behavior of a tool or library
- Project convention created or changed (naming, structure, workflow, code rule)
- Durable project fact: schema, structure, pipeline, path, known bug with an identified cause
- Correction of something already memorized that turned out wrong or outdated

Not candidates:
- Progress, completed tasks, pending items (already in the log)
- Investigations without a conclusion
- Implementation details that don't generalize
- Items already memorized with no change

If there are no candidates, skip to 2.5.

### 2.2 Check for duplicates

For each candidate, before writing:
- `grep -ril "<key-term>" <vault>/permanent/`
- `grep -ril "<key-term>" <project_dir>/architecture/decisions/ 2>/dev/null`
- `grep -ril "<key-term>" <project_dir>/CLAUDE.md <project_dir>/data <project_dir>/architecture <project_dir>/features <project_dir>/pipeline 2>/dev/null`
- `grep -i "<key-term>" ./CLAUDE.md`

If an equivalent note exists: update it (the `updated` field and the content). Never create a duplicate.
If it exists but the session contradicts it: update it and record the change in the note body ("Updated on YYYY-MM-DD: ...").

### 2.3 Write by destination

- **Project decision:** one note per decision. Create `<project_dir>/architecture/decisions/YYYY-MM-DD-NN-short-title.md` (kebab-case; the date the decision was made; `NN` is its two-digit order within that day, `01` for the first, so list the folder before naming; /resume finds the newest by filename) following `<vault>/templates/decision-note.md`: frontmatter with `type: decision`, `status: active`, `project`, `area` and tags `[<project>, decision]`, then the sections `## Context`, `## Alternatives`, `## Decision`, `## Rationale` and `## Related` (at least 2 wikilinks: the project map by path and a related note). Leave out a section that has nothing to say rather than padding it. Never rewrite an existing decision to change what was decided: write a new note that says which one it replaces under `## Related`, then set the old note's `status: archived`, bump its `updated`, and add the line `Superseded by [[new-note]].` under its title. Without a project folder: the decision stays in the log only.
- **Reusable insight:** create `<vault>/permanent/<kebab-case>.md` with complete frontmatter (title, tags, created, updated, status: permanent, type: concept, plus the `project` and `area` of the session it came from), 1 concept per note, at least 2 wikilinks to existing notes (list `permanent/` first to link real names). Then append to `## Permanent facts` (see below) a line `- [[note-name]]: one-line summary`. Only the pointer, never the content; when updating a note that already has a pointer, don't duplicate the line.
- **Durable project fact:** if a matching note exists under `<project_dir>/` (schema → `data/`, component or structure → `architecture/`, feature → `features/`, pipeline → `pipeline/`), update that note (content and `updated` field). If not, append a line `- fact in one line` to `## Permanent facts`. Never write a secret, only the config name.
- **Project convention:** PROPOSE the line to add to the "## Conventions" section of the project's `CLAUDE.md` and ask for confirmation (y/n) before writing. It is the only destination that needs confirmation, because it changes the agent's behavior in the project. Ask only after finishing the other writes and the report, and record the proposal under `## Pending` in the log so it isn't lost if no answer comes.

`## Permanent facts` lives in `<project_dir>/CLAUDE.md`, the file /resume reads as the project's memory. Create the section at the end of the file if it doesn't exist; if the file doesn't exist, create it with frontmatter (title, tags, created, updated) and the section. The file and the section are only created at the moment a line is written to them; a /save that ends in "nothing to consolidate" neither creates nor changes `<project_dir>/CLAUDE.md`. With `project_dir=NONE` there is no pointer: the fact stays in the log and the note in `permanent/` is enough.

Auto-archive: if `<project_dir>/CLAUDE.md` grows past 300 lines, move the oldest sections to `<project_dir>/architecture/claude-archive.md`, keep the essentials in CLAUDE.md (stack, rules, active conventions, pointers) and add "Full history in [[claude-archive]]".

### 2.4 Link

Add [[wikilinks]] to every note created or updated in the "Notes created or updated" section of the Phase 1 session log.

Keep the maps current, one line per new note, never a duplicate line:
- A note **created** under `<project_dir>/` (the session log included): add `- [[note-name]]: one-line summary` to the matching section of `<project_dir>/_moc.md` (Architecture, Decisions, Pipeline, Data, Features, Session logs; add the section if the map lacks it). Skip when the project has no `_moc.md`; don't create one here.
- A note **created** in `<vault>/permanent/`: add the same kind of line under the best-fitting heading of `## Permanent notes` in `<vault>/index.md`, and under "Permanent notes from this project" in `<project_dir>/_moc.md` when there is one.
- With `project_dir=NONE`: add the session log to "Session logs without a project folder" in `<vault>/index.md`, newest first.
- A new project folder: add it under `## Projects` in `<vault>/index.md` with a path link, `[[work/<project>/_moc|<project>]]`. Every project's map is named `_moc.md`, so a bare `[[_moc]]` is ambiguous.
These files count as "updated" for Phase 3.

### 2.5 Report

Run Phase 3 first, then always finish with:

```
Session log: <path>
Memory:
- created: <path> (reason in one line)
- updated: <path> (reason in one line)
Commit: <short hash> (N files), not pushed. Run /sync to push.
```
or
```
Session log: <path>
Memory: nothing to consolidate this session
Commit: <short hash> (1 file), not pushed. Run /sync to push.
```
When Phase 3 made no commit, the last line is `Commit: none (<reason>)`.

## Phase 3: Commit to the vault repo (always, before the report)

Other sessions write to the same vault folder at the same time, so commit only what this /save wrote.

1. Skip this phase when the vault is not a git repository (`git -C "<vault>" rev-parse --is-inside-work-tree` fails): reason `vault is not a git repo`.
2. Build the list of paths this /save created or changed: the session log plus every file in "Notes created or updated". Nothing else, even when `git status` shows more.
3. Commit exactly those paths, in one Bash call:
   ```bash
   git -C "<vault>" add -- <path1> <path2> ...
   git -C "<vault>" commit -q -m "<message>" -- <path1> <path2> ...
   git -C "<vault>" log --oneline -1
   ```
   Message: `Add session log: <project>, <short description>` when only the log was written, or `Save <project> session: <short description>` when memory was consolidated too. No attribution lines. Never use `git add -A` or `git commit -a` here.
4. If git reports `index.lock`, another session is committing: wait a few seconds and try once more. If it fails again, leave the files uncommitted and report `Commit: none (index locked, run /sync later)`.
5. Never push, pull, rebase or amend in /save. `/sync` does that.
6. A project convention confirmed after the report (2.3) gets its own commit, with the same rules, for the project's `CLAUDE.md` alone.
