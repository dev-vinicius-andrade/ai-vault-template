#!/usr/bin/env bash
# setup.sh — One-step setup for the AI vault on a new machine
# Usage: ./setup.sh [vault-path]
#   If vault-path is omitted, uses the directory where this script lives.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
VAULT_PATH="${1:-$SCRIPT_DIR}"

echo "==> Setting up AI vault at: $VAULT_PATH"

# 1. Export VAULT_DIR in shell profile
if [[ -n "${ZSH_VERSION:-}" ]] || [[ "$SHELL" == */zsh ]]; then
  PROFILE="$HOME/.zshrc"
elif [[ -n "${BASH_VERSION:-}" ]] || [[ "$SHELL" == */bash ]]; then
  PROFILE="$HOME/.bashrc"
else
  PROFILE="$HOME/.profile"
fi

EXPORT_LINE="export VAULT_DIR=\"$VAULT_PATH\""
if ! grep -qF "VAULT_DIR" "$PROFILE" 2>/dev/null; then
  echo "" >> "$PROFILE"
  echo "# Obsidian AI vault path" >> "$PROFILE"
  echo "$EXPORT_LINE" >> "$PROFILE"
  echo "    Added VAULT_DIR to $PROFILE"
else
  echo "    VAULT_DIR already present in $PROFILE (skipped)"
fi
export VAULT_DIR="$VAULT_PATH"

# 2. Install slash commands
COMMANDS_DIR="$HOME/.claude/commands"
mkdir -p "$COMMANDS_DIR"
for cmd in save.md resume.md memorize.md sync.md; do
  if [[ -f "$VAULT_PATH/commands/$cmd" ]]; then
    cp "$VAULT_PATH/commands/$cmd" "$COMMANDS_DIR/$cmd"
    echo "    Installed /${cmd%.md} command"
  else
    echo "    WARNING: $VAULT_PATH/commands/$cmd not found"
  fi
done

# 3. Append vault instructions to global CLAUDE.md
CLAUDE_MD="$HOME/.claude/CLAUDE.md"
MARKER="## Persistent Memory Vault"
if ! grep -qF "$MARKER" "$CLAUDE_MD" 2>/dev/null; then
  cat >> "$CLAUDE_MD" << 'INSTRUCTIONS'

## Persistent Memory Vault
All projects use the Obsidian AI vault at `$VAULT_DIR`.
- On session start: run `/resume` to load prior context
- On session end or pause: run `/save` to persist decisions and status
- Mid-session insights: run `/memorize` to pin them immediately
- To push notes or pull other machines' notes: run `/sync`
- Always read `<vault>/CLAUDE.md` before writing notes
INSTRUCTIONS
  echo "    Added vault instructions to $CLAUDE_MD"
else
  echo "    Vault instructions already present in $CLAUDE_MD (skipped)"
fi

# 4. Register the SessionStart / SessionEnd hooks in ~/.claude/settings.json
if command -v python3 >/dev/null 2>&1; then
  python3 "$VAULT_PATH/hooks/vault_hook.py" install | sed 's/^/    /'
else
  echo "    WARNING: python3 not found; hooks not installed (run hooks/vault_hook.py install later)"
fi

echo ""
echo "==> Setup complete!"
echo "    Reload your shell: source $PROFILE"
echo "    Open '$VAULT_PATH' as an Obsidian vault"
echo "    Enable the Templates core plugin → folder: templates/"