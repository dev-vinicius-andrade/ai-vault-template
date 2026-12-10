# /resume — Load Context from the Previous Session

When you receive this command, do the following:

## Vault detection (by project, never by a fixed path)
1. Run this block (one Bash call) and use the printed `vault=` as `<vault>`, `project=` as `<project>`, `project_dir=` as `<project_dir>` and `logs=` as the log folder for the rest of the command:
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
   - `project_dir=NONE`: say so. The first `/save` from this repo creates the folder; if the repo belongs to an existing project, suggest adding its folder name to that project's `repos:`. From `<vault>/logs/` load only the logs of this project (frontmatter `project:` or a tag equal to `<project>`), never another project's. Don't create a vault folder.
2. Also read the general rules in `<vault>/CLAUDE.md` and, if it exists, `<project_dir>/_moc.md`.

## Load context
1. Read `<project_dir>/CLAUDE.md` if it exists (the project's permanent memory, including `## Permanent facts`).
2. Split the logs in `<logs>`, newest first, into **rich** (written by `/save`) and **automatic** (stub from the SessionEnd hook, with `auto-log` in the tags):
   ```bash
   cd "<logs>" && for f in $(ls -t); do grep -q '^  - auto-log[[:space:]]*$' "$f" && echo "auto $f" || echo "rich $f"; done | head -20
   ```
3. Read the last 3 **rich** logs (or the requested number). From the automatic logs newer than the last rich one, read only the frontmatter and `## Stats`: they go in one line ("since then: N short sessions, no rich log").
4. Read the 3 most recent decisions: one file each in `<project_dir>/architecture/decisions/`, named `YYYY-MM-DD-NN-short-title.md`, so the last names in `ls` order are the newest (`ls "<project_dir>/architecture/decisions" | tail -3`). Skip a decision whose `status` is `archived` unless nothing newer covers the topic. No such folder: the project has no recorded decisions.
5. A pending item in a log is a snapshot of the past. A deadline quoted in memory ("by 10/10") counts as pending only if the date hasn't passed.

## Variants
- `/resume` → loads the last 3 session logs
- `/resume 5` → loads the last 5 session logs
- `/resume batch` → loads the last 3 logs + searches "batch" across all logs
- `/resume 5 auth` → loads the last 5 + searches "auth"

## Output
Present a compact summary:
- **Vault:** the resolved path (and the project)
- **Last session:** date + what was done
- **Recent decisions:** the last 3 decision notes from architecture/decisions/ (title and one line each)
- **Pending tasks:** the `- [ ]` items from recent logs, already checked in step 5
- **State for resume:** the "State for resume" section of the latest rich log
- **Active context:** which part of the project was being worked on

End with: "Context loaded. What are we working on today?"
