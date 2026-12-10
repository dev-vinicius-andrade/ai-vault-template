# setup.ps1 — One-step setup for the AI vault on Windows
# Usage: .\setup.ps1 [-VaultPath "C:\path\to\ai-vault"]
# If VaultPath is omitted, uses the directory where this script lives.

param(
    [string]$VaultPath = ""
)

$ErrorActionPreference = "Stop"

if (-not $VaultPath) {
    $VaultPath = Split-Path -Parent $MyInvocation.MyCommand.Path
}

Write-Host "==> Setting up AI vault at: $VaultPath" -ForegroundColor Cyan

# 1. Set VAULT_DIR as user environment variable (persistent across sessions)
$currentValue = [Environment]::GetEnvironmentVariable("VAULT_DIR", "User")
if ($currentValue -ne $VaultPath) {
    [Environment]::SetEnvironmentVariable("VAULT_DIR", $VaultPath, "User")
    Write-Host "  Added VAULT_DIR to user environment variables" -ForegroundColor Green
} else {
    Write-Host "  VAULT_DIR already set correctly (skipped)" -ForegroundColor Yellow
}
$env:VAULT_DIR = $VaultPath

# 2. Install slash commands
$CommandsDir = Join-Path $env:USERPROFILE ".claude\commands"
if (-not (Test-Path $CommandsDir)) {
    New-Item -ItemType Directory -Path $CommandsDir -Force | Out-Null
}

foreach ($cmd in @("save.md", "resume.md", "memorize.md", "sync.md")) {
    $src = Join-Path $VaultPath "commands\$cmd"
    $dst = Join-Path $CommandsDir $cmd
    if (Test-Path $src) {
        Copy-Item $src $dst -Force
        $name = $cmd -replace '\.md$', ''
        Write-Host "  Installed /$name command" -ForegroundColor Green
    } else {
        Write-Host "  WARNING: $src not found" -ForegroundColor Red
    }
}

# 3. Append vault instructions to global CLAUDE.md
$ClaudeMd = Join-Path $env:USERPROFILE ".claude\CLAUDE.md"
$Marker = "## Persistent Memory Vault"

$instructions = @"

## Persistent Memory Vault
All projects use the Obsidian AI vault at `$VAULT_DIR`.
- On session start: run ``/resume`` to load prior context
- On session end or pause: run ``/save`` to persist decisions and status
- Mid-session insights: run ``/memorize`` to pin them immediately
- To push notes or pull other machines' notes: run ``/sync``
- Always read ``<vault>/CLAUDE.md`` before writing notes
"@

if (-not (Test-Path $ClaudeMd)) {
    New-Item -ItemType File -Path $ClaudeMd -Force | Out-Null
}

$content = Get-Content $ClaudeMd -Raw -ErrorAction SilentlyContinue
if ($content -notlike "*$Marker*") {
    Add-Content -Path $ClaudeMd -Value $instructions
    Write-Host "  Added vault instructions to $ClaudeMd" -ForegroundColor Green
} else {
    Write-Host "  Vault instructions already present in $ClaudeMd (skipped)" -ForegroundColor Yellow
}

# 4. Register the SessionStart / SessionEnd hooks in ~/.claude/settings.json
if (Get-Command python -ErrorAction SilentlyContinue) {
    python (Join-Path $VaultPath "hooks\vault_hook.py") install | ForEach-Object { Write-Host "  $_" -ForegroundColor Green }
} else {
    Write-Host "  WARNING: python not found; hooks not installed (run hooks\vault_hook.py install later)" -ForegroundColor Red
}

Write-Host ""
Write-Host "==> Setup complete!" -ForegroundColor Cyan
Write-Host "  Restart your terminal or run: refreshenv (if using Chocolatey)"
Write-Host "  Open '$VaultPath' as an Obsidian vault"
Write-Host "  Enable the Templates core plugin -> folder: templates/"