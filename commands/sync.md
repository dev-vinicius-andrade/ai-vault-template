# /sync — Sync the Vault with its Remote

Brings the vault repo in line with its remote: commits notes that sessions left uncommitted, pulls what other machines pushed, and pushes. /save commits its own files but never pushes; this command does. Run it after /save, before switching machines, or when /resume shows old context.

When you receive this command, do the following:

## Vault detection
Only the vault path is needed, not the project. Run this block (one Bash call). It is the first lines of the detection block in /resume and /save; keep them the same.
```bash
vault=$VAULT_DIR
# Windows: a session started before VAULT_DIR was set doesn't inherit it; read the user-level value
[ -z "$vault" ] && command -v powershell.exe >/dev/null 2>&1 && vault=$(powershell.exe -NoProfile -Command "[Environment]::GetEnvironmentVariable('VAULT_DIR','User')" 2>/dev/null | tr -d '\r')
vault=${vault:-$HOME/vault}
command -v cygpath >/dev/null 2>&1 && vault=$(cygpath -u "$vault")
[ -d "$vault" ] || echo "WARNING: vault not found at $vault (set VAULT_DIR)"
git -C "$vault" rev-parse --is-inside-work-tree >/dev/null 2>&1 || echo "NOT-A-GIT-REPO"
echo "vault=$vault branch=$(git -C "$vault" branch --show-current 2>/dev/null) remote=$(git -C "$vault" remote 2>/dev/null | head -1)"
```
Stop and say why when the vault is missing, is not a git repo, has no remote, or is in the middle of a rebase or merge (`git -C "<vault>" status` says so). Don't try to repair a half-finished rebase or merge without asking.

## Step 1: Look
```bash
git -C "<vault>" fetch -q
git -C "<vault>" status -sb
```
Note the ahead/behind counts and the list of changed and untracked files.

## Step 2: Commit pending notes
Skip when the working tree is clean.

1. Scan every changed or untracked file for secrets before staging:
   ```bash
   cd "<vault>" && { git diff --name-only; git ls-files -o --exclude-standard; } | tr '\n' '\0' | xargs -0 -r grep -nEi '(ghp_|github_pat_|gho_|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY|xox[bap]-|eyJ[A-Za-z0-9_-]{20,}\.|(password|passwd|secret|token|api[_-]?key)[[:space:]]*[:=][[:space:]]*[^[:space:]]{8,})' | cut -c1-160
   ```
   A real secret: stop, show the file and line number (not the value), and commit nothing from that file. A false hit (a note that talks about tokens): go on, and say so in the report.
2. Leave out anything that is not a note or vault config: files outside the documented folders, binaries over 5 MB, editor swap files. Name them in the report.
3. Stage the rest by path and commit. Group by origin when it is obvious, one commit per group at most three groups, otherwise one commit:
   - session logs: `Add session logs: <project>, <project>`
   - permanent notes: `Add permanent notes: <topics>`
   - everything else: `Sync vault notes (N files)`
   No attribution lines. Never amend a commit that already exists.

## Step 3: Pull
Skip when not behind.
```bash
git -C "<vault>" pull --rebase --autostash
```
On conflict:
- Append-only lists (a `## Permanent facts` list, a section of `_moc.md` or `index.md`, a log's lists): keep both sides, remote entries first, then continue the rebase.
- The same lines edited on both sides, or anything you can't merge without choosing: run `git -C "<vault>" rebase --abort`, report the files, and stop. The local commits stay intact.
- Never resolve by dropping one side, and never use `--force`, `reset --hard` or `checkout --` on notes.

## Step 4: Push
Skip when nothing is ahead.
```bash
git -C "<vault>" push
```
Rejected because the remote moved again: repeat Step 3 once, then push. Never force-push.

## Variants
- `/sync` → commit pending notes, pull, push
- `/sync status` → Step 1 only, change nothing
- `/sync pull` → Steps 1 and 3 only: no commit, no push (good at the start of a session)

## Output
```
Vault: <path> (<branch>)
Committed: <short hash> <message> (N files), or "nothing to commit"
Pulled: N commits, or "up to date"
Pushed: N commits, or "nothing to push"
Left out: <path> (reason), only when something was left out
```
End with the state from `git -C "<vault>" status -sb`: in sync, or what is still ahead, behind or uncommitted and why.
