#!/usr/bin/env python3
"""MCP server for the AI Vault Obsidian knowledge base.

Exposes vault operations as MCP tools so any MCP client (Claude Code, Claude
Desktop, etc.) can search, read, create and update notes without learning the
vault's folder conventions or frontmatter rules.

Run:
    .venv/bin/python server.py          # stdio transport (default)
    .venv/bin/python server.py --sse    # SSE transport on port 8765

Environment:
    VAULT_DIR   path to the vault root (default: parent of mcp-server/)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

import yaml
try:
    from mcp.server.fastmcp import FastMCP as MCPServer
except (ImportError, ModuleNotFoundError):
    from mcp.server.mcpserver import MCPServer

# ---------------------------------------------------------------------------
# Vault helpers (adapted from scripts/lint-vault.py)
# ---------------------------------------------------------------------------

SKIP_DIRS = {".git", ".obsidian", ".github", "node_modules", ".venv"}
NOT_NOTES = {"templates", "commands", "skill", "scripts", "hooks", "graphify", "chats", "bases", "mcp-server"}
ROOT_NOT_NOTES = {"README.md", "CLAUDE.md"}
NAME_EXCEPTIONS = {"CLAUDE.md", "README.md", "_moc.md", "index.md"}

REQUIRED_FM_KEYS = ["title", "tags", "created", "updated", "status", "type"]
ALLOWED_STATUS = {"active", "draft", "archived", "completed", "permanent"}
ALLOWED_TYPE = {"permanent", "fleeting", "log", "feature", "decision", "concept"}
ALLOWED_AREA = {"work", "personal"}

class _VaultEncoder(json.JSONEncoder):
    """JSON encoder that handles date/datetime objects from YAML parsing."""
    def default(self, o):
        if isinstance(o, (date, datetime)):
            return o.isoformat()
        return super().default(o)


def _json_dumps(obj, **kwargs) -> str:
    return json.dumps(obj, cls=_VaultEncoder, **kwargs)


KEBAB_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*\.md$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
WIKILINK_RE = re.compile(r"\[\[([^\]\|#\n]+)(?:#[^\]\|\n]*)?(?:\|[^\]\n]*)?\]\]")


def _parse_frontmatter(text: str) -> tuple[dict[str, Any] | None, str]:
    """Return (frontmatter dict, body text) or (None, full text)."""
    if not text.startswith("---"):
        return None, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return None, text
    try:
        fm = yaml.safe_load(parts[1])
    except yaml.YAMLError:
        return None, text
    if not isinstance(fm, dict):
        return None, text
    return fm, parts[2].lstrip("\n")


def _today() -> str:
    return date.today().isoformat()


class VaultIndex:
    """In-memory index of vault files, rebuilt on demand."""

    def __init__(self, root: Path):
        self.root = root
        self.files: list[str] = []  # posix-relative paths
        self.by_name: dict[str, list[str]] = {}
        self._build()

    def _build(self) -> None:
        self.files.clear()
        self.by_name.clear()
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for name in sorted(filenames):
                rel = os.path.relpath(os.path.join(dirpath, name), self.root)
                self.files.append(rel.replace(os.sep, "/"))
        for rel in self.files:
            base = rel.rsplit("/", 1)[-1]
            keys = {base.lower()}
            if base.endswith(".md"):
                keys.add(base[:-3].lower())
            for key in keys:
                self.by_name.setdefault(key, []).append(rel)

    def reload(self) -> None:
        self._build()

    def is_note(self, rel: str) -> bool:
        parts = rel.split("/")
        if not rel.endswith(".md") or parts[0] in NOT_NOTES:
            return False
        return not (len(parts) == 1 and rel in ROOT_NOT_NOTES)

    def resolve_wikilink(self, target: str) -> list[str]:
        t = target.strip().lower().replace("\\", "/")
        if "/" not in t:
            return list(self.by_name.get(t, []))
        return [
            f for f in self.files
            if f.lower() in (t, t + ".md")
            or f.lower().endswith(("/" + t, "/" + t + ".md"))
        ]

    def search_notes(
        self,
        query: str | None = None,
        project: str | None = None,
        tag: str | None = None,
        note_type: str | None = None,
        status: str | None = None,
        area: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        q_lower = query.lower() if query else None
        tag_lower = tag.lower() if tag else None

        for rel in self.files:
            if not self.is_note(rel):
                continue
            if area and not rel.startswith(area + "/"):
                continue
            if project:
                prefix = f"{area}/" if area else ""
                if not rel.startswith(f"{prefix}{project}/"):
                    # Also check frontmatter project field below
                    pass

            abs_path = self.root / rel
            try:
                text = abs_path.read_text(encoding="utf-8-sig")
            except OSError:
                continue

            fm, body = _parse_frontmatter(text)
            if fm is None:
                continue

            # Filter by frontmatter fields
            if project and str(fm.get("project", "")).lower() != project.lower():
                if not rel.startswith(f"{project}/") and not rel.startswith(f"work/{project}/") and not rel.startswith(f"personal/{project}/"):
                    continue
            if tag_lower:
                tags = fm.get("tags", [])
                if isinstance(tags, str):
                    tags = [t.strip() for t in tags.split(",")]
                if not any(str(t).lower() == tag_lower for t in tags):
                    continue
            if note_type and str(fm.get("type", "")).lower() != note_type.lower():
                continue
            if status and str(fm.get("status", "")).lower() != status.lower():
                continue
            if area and str(fm.get("area", "")).lower() != area.lower():
                continue

            # Text search in title + body
            if q_lower:
                haystack = (str(fm.get("title", "")) + " " + body).lower()
                if q_lower not in haystack:
                    continue

            results.append({
                "path": rel,
                "title": fm.get("title", rel),
                "type": fm.get("type"),
                "status": fm.get("status"),
                "project": fm.get("project"),
                "updated": fm.get("updated"),
            })
            if len(results) >= limit:
                break

        # Sort by updated descending
        results.sort(key=lambda r: str(r.get("updated", "")), reverse=True)
        return results


# ---------------------------------------------------------------------------
# MCP Server
# ---------------------------------------------------------------------------

def get_vault_root() -> Path:
    env = os.environ.get("VAULT_DIR")
    if env:
        return Path(env)
    # Default: parent of mcp-server/ directory
    return Path(__file__).resolve().parent.parent


vault_root = get_vault_root()
index = VaultIndex(vault_root)

mcp = MCPServer(
    "ai-vault",
    instructions=(
        "MCP server for the AI Vault Obsidian knowledge base. "
        "Use these tools to search, read, create and update vault notes. "
        "All notes use YAML frontmatter with required keys: title, tags, created, updated, status, type. "
        "Filenames must be kebab-case. Internal links use [[wikilinks]]. "
        "Projects live under work/<name>/ or personal/<name>/. "
        "Run lint after creating or editing notes."
    ),
)


@mcp.tool()
def search_notes(
    query: str | None = None,
    project: str | None = None,
    tag: str | None = None,
    note_type: str | None = None,
    status: str | None = None,
    area: str | None = None,
    limit: int = 50,
) -> str:
    """Search vault notes by text, project, tag, type, status or area.

    Returns matching notes sorted by most recently updated. At least one
    filter should be provided; omitting all returns the most recent notes.

    Args:
        query: free-text search in title and body
        project: filter by project name (e.g. "ai-vault", "my-project")
        tag: filter by a single tag (e.g. "dotnet", "infrastructure")
        note_type: one of permanent, fleeting, log, feature, decision, concept
        status: one of active, draft, archived, completed, permanent
        area: "work" or "personal"
        limit: max results (default 50)
    """
    index.reload()
    results = index.search_notes(
        query=query, project=project, tag=tag,
        note_type=note_type, status=status, area=area, limit=limit,
    )
    return _json_dumps(results, indent=2, ensure_ascii=False)


@mcp.tool()
def read_note(path: str) -> str:
    """Read a vault note by its relative path or wikilink target.

    Returns the full note content including frontmatter. The path can be:
    - A relative path: "personal/ai-vault/logs/2026-11-18-vault-project-lookup-fix.md"
    - A wikilink target: "dotnet-gc-heap-limit-hidden-oom"
    - A filename: "_moc.md" (resolves to all matches)

    Args:
        path: relative path or wikilink target
    """
    index.reload()

    # Try as direct relative path first
    abs_path = vault_root / path
    if abs_path.exists() and abs_path.is_file():
        return abs_path.read_text(encoding="utf-8-sig")

    # Try as wikilink target
    matches = index.resolve_wikilink(path)
    if len(matches) == 1:
        return (vault_root / matches[0]).read_text(encoding="utf-8-sig")
    if len(matches) > 1:
        return _json_dumps({
            "error": "ambiguous",
            "matches": matches,
            "hint": "provide a more specific path",
        }, indent=2)

    return _json_dumps({"error": "not_found", "path": path}, indent=2)


@mcp.tool()
def list_project(project: str, area: str | None = None) -> str:
    """List all notes in a project folder.

    Args:
        project: project name (e.g. "ai-vault", "my-project")
        area: "work" or "personal" (searches both if omitted)
    """
    index.reload()
    notes = []
    for rel in index.files:
        if not index.is_note(rel):
            continue
        parts = rel.split("/")
        if len(parts) < 2:
            continue
        if area:
            if parts[0] != area or parts[1] != project:
                continue
        else:
            if parts[1] != project:
                continue

        abs_path = vault_root / rel
        try:
            text = abs_path.read_text(encoding="utf-8-sig")
        except OSError:
            continue
        fm, _ = _parse_frontmatter(text)
        notes.append({
            "path": rel,
            "title": fm.get("title", rel) if fm else rel,
            "type": fm.get("type") if fm else None,
            "status": fm.get("status") if fm else None,
            "updated": fm.get("updated") if fm else None,
        })

    notes.sort(key=lambda n: str(n.get("updated", "")), reverse=True)
    return _json_dumps(notes, indent=2, ensure_ascii=False)


@mcp.tool()
def create_note(
    path: str,
    title: str,
    content: str,
    tags: list[str],
    note_type: str = "permanent",
    status: str = "active",
    project: str | None = None,
    area: str | None = None,
) -> str:
    """Create a new vault note with proper frontmatter.

    The file is written with YAML frontmatter followed by the body content.
    Parent directories are created automatically.

    Args:
        path: relative path within the vault (e.g. "personal/my-project/features/auth-flow.md")
        title: note title for frontmatter
        content: markdown body (after frontmatter)
        tags: list of tags (e.g. ["dotnet", "performance"])
        note_type: one of permanent, fleeting, log, feature, decision, concept
        status: one of active, draft, archived, completed, permanent
        project: project name for frontmatter
        area: "work" or "personal" for frontmatter
    """
    if note_type not in ALLOWED_TYPE:
        return _json_dumps({"error": f"invalid type: {note_type}", "allowed": sorted(ALLOWED_TYPE)})
    if status not in ALLOWED_STATUS:
        return _json_dumps({"error": f"invalid status: {status}", "allowed": sorted(ALLOWED_STATUS)})
    if area and area not in ALLOWED_AREA:
        return _json_dumps({"error": f"invalid area: {area}", "allowed": sorted(ALLOWED_AREA)})

    basename = path.rsplit("/", 1)[-1]
    if basename not in NAME_EXCEPTIONS and not KEBAB_RE.match(basename):
        return _json_dumps({"error": f"filename must be kebab-case: {basename}"})

    today = _today()
    fm: dict[str, Any] = {
        "title": title,
        "tags": tags,
        "created": today,
        "updated": today,
        "status": status,
        "type": note_type,
    }
    if project:
        fm["project"] = project
    if area:
        fm["area"] = area

    fm_text = yaml.dump(fm, default_flow_style=False, allow_unicode=True, sort_keys=False)
    full_text = f"---\n{fm_text}---\n\n{content}\n"

    abs_path = vault_root / path
    if abs_path.exists():
        return _json_dumps({"error": "file already exists", "path": path})

    abs_path.parent.mkdir(parents=True, exist_ok=True)
    abs_path.write_text(full_text, encoding="utf-8")
    index.reload()

    return _json_dumps({"created": path, "title": title}, indent=2)


@mcp.tool()
def update_note(
    path: str,
    content: str | None = None,
    title: str | None = None,
    tags: list[str] | None = None,
    status: str | None = None,
    append: bool = False,
) -> str:
    """Update an existing vault note's body and/or frontmatter.

    Updates the 'updated' date automatically. When append is True, content
    is appended to the body instead of replacing it.

    Args:
        path: relative path within the vault
        content: new body text (replaces existing unless append=True)
        title: new title (updates frontmatter)
        tags: new tags list (replaces existing)
        status: new status value
        append: if True, append content to body instead of replacing
    """
    abs_path = vault_root / path
    if not abs_path.exists():
        return _json_dumps({"error": "not_found", "path": path})

    text = abs_path.read_text(encoding="utf-8-sig")
    fm, body = _parse_frontmatter(text)
    if fm is None:
        return _json_dumps({"error": "no frontmatter found", "path": path})

    if status and status not in ALLOWED_STATUS:
        return _json_dumps({"error": f"invalid status: {status}", "allowed": sorted(ALLOWED_STATUS)})

    # Update frontmatter fields
    if title is not None:
        fm["title"] = title
    if tags is not None:
        fm["tags"] = tags
    if status is not None:
        fm["status"] = status
    fm["updated"] = _today()

    # Update body
    if content is not None:
        if append:
            body = body.rstrip("\n") + "\n\n" + content + "\n"
        else:
            body = content + "\n" if not content.endswith("\n") else content

    fm_text = yaml.dump(fm, default_flow_style=False, allow_unicode=True, sort_keys=False)
    full_text = f"---\n{fm_text}---\n\n{body}"

    abs_path.write_text(full_text, encoding="utf-8")
    index.reload()

    return _json_dumps({"updated": path, "title": fm.get("title")}, indent=2)


@mcp.tool()
def lint_vault(paths: list[str] | None = None, strict: bool = False) -> str:
    """Run the vault linter to check note conventions.

    Checks frontmatter, dates, filenames, wikilinks, and link density.
    Optionally restrict to specific paths.

    Args:
        paths: limit checking to these paths (omit for full vault)
        strict: treat warnings as errors
    """
    import subprocess

    cmd = [
        str(vault_root / "mcp-server" / ".venv" / "bin" / "python3"),
        str(vault_root / "scripts" / "lint-vault.py"),
    ]
    if strict:
        cmd.append("--strict")
    if paths:
        cmd.extend(paths)

    result = subprocess.run(cmd, capture_output=True, text=True, cwd=str(vault_root))
    output = {
        "exit_code": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "ok": result.returncode == 0,
    }
    return _json_dumps(output, indent=2, ensure_ascii=False)


@mcp.tool()
def resolve_link(target: str) -> str:
    """Resolve a wikilink target to its file path(s).

    Useful for checking whether a [[link]] target exists and where it points.

    Args:
        target: the wikilink target (without brackets), e.g. "dotnet-gc-heap-limit-hidden-oom"
    """
    index.reload()
    matches = index.resolve_wikilink(target)
    return _json_dumps({"target": target, "matches": matches}, indent=2)


@mcp.tool()
def get_backlinks(path: str) -> str:
    """Find all notes that link to the given note.

    Args:
        path: relative path or wikilink target of the note
    """
    index.reload()

    # Resolve to canonical path
    abs_path = vault_root / path
    if abs_path.exists():
        canonical = path
    else:
        matches = index.resolve_wikilink(path)
        if len(matches) == 1:
            canonical = matches[0]
        else:
            return _json_dumps({"error": "not_found or ambiguous", "path": path, "matches": matches})

    # Extract the link targets we should match against
    canonical_lower = canonical.lower()
    stem_lower = canonical.rsplit("/", 1)[-1].removesuffix(".md").lower()

    backlinks: list[dict[str, str]] = []
    for rel in index.files:
        if not index.is_note(rel):
            continue
        try:
            text = (vault_root / rel).read_text(encoding="utf-8-sig")
        except OSError:
            continue
        for m in WIKILINK_RE.finditer(text):
            target = m.group(1).strip().lower().replace("\\", "/")
            if target == canonical_lower or target == stem_lower:
                fm, _ = _parse_frontmatter(text)
                backlinks.append({
                    "path": rel,
                    "title": fm.get("title", rel) if fm else rel,
                })
                break

    return _json_dumps(backlinks, indent=2, ensure_ascii=False)


@mcp.tool()
def search_recipes(query: str | None = None, system: str | None = None, status: str | None = None) -> str:
    """Search vault recipes (proven procedures in recipes/).

    Recipes are parameterized, repeatable tasks named <system>-<verb>-<object>.md.
    Use before operational work (create VM, deploy, restart) and after to record or fix.

    Args:
        query: free-text search in title and body
        system: filter by system tag (e.g. "proxmox", "kubernetes")
        status: "active" (verified) or "draft" (not yet proven)
    """
    index.reload()
    results: list[dict[str, Any]] = []
    q_lower = query.lower() if query else None

    for rel in index.files:
        if not rel.startswith("recipes/") or rel == "recipes/_moc.md":
            continue
        if not rel.endswith(".md"):
            continue

        abs_path = vault_root / rel
        try:
            text = abs_path.read_text(encoding="utf-8-sig")
        except OSError:
            continue

        fm, body = _parse_frontmatter(text)
        if fm is None:
            continue

        if status and str(fm.get("status", "")).lower() != status.lower():
            continue
        if system:
            fm_system = str(fm.get("system", "")).lower()
            tags = fm.get("tags", [])
            if isinstance(tags, str):
                tags = [t.strip().lower() for t in tags.split(",")]
            else:
                tags = [str(t).lower() for t in tags]
            if fm_system != system.lower() and system.lower() not in tags:
                continue
        if q_lower:
            haystack = (str(fm.get("title", "")) + " " + body).lower()
            if q_lower not in haystack:
                continue

        results.append({
            "path": rel,
            "title": fm.get("title", rel),
            "system": fm.get("system"),
            "action": fm.get("action"),
            "status": fm.get("status"),
            "risk": fm.get("risk"),
            "verified": fm.get("verified"),
            "updated": fm.get("updated"),
        })

    results.sort(key=lambda r: str(r.get("updated", "")), reverse=True)
    return _json_dumps(results, indent=2, ensure_ascii=False)


@mcp.resource("vault://index")
def vault_index_resource() -> str:
    """The vault's index.md entry point."""
    idx = vault_root / "index.md"
    if idx.exists():
        return idx.read_text(encoding="utf-8-sig")
    return "index.md not found"


@mcp.resource("vault://projects")
def vault_projects_resource() -> str:
    """List of all project folders in the vault."""
    projects: list[dict[str, str]] = []
    for area in ("work", "personal"):
        area_dir = vault_root / area
        if not area_dir.is_dir():
            continue
        for child in sorted(area_dir.iterdir()):
            if child.is_dir() and not child.name.startswith("."):
                moc = child / "_moc.md"
                title = child.name
                if moc.exists():
                    text = moc.read_text(encoding="utf-8-sig")
                    fm, _ = _parse_frontmatter(text)
                    if fm and "title" in fm:
                        title = fm["title"]
                projects.append({"area": area, "name": child.name, "title": title})
    return _json_dumps(projects, indent=2, ensure_ascii=False)


@mcp.resource("vault://recipes")
def vault_recipes_resource() -> str:
    """The recipes map (recipes/_moc.md) listing all proven procedures."""
    moc = vault_root / "recipes" / "_moc.md"
    if moc.exists():
        return moc.read_text(encoding="utf-8-sig")
    return "recipes/_moc.md not found"


@mcp.resource("vault://templates")
def vault_templates_resource() -> str:
    """List of available note templates with their frontmatter fields."""
    templates_dir = vault_root / "templates"
    if not templates_dir.is_dir():
        return _json_dumps([])
    result = []
    for f in sorted(templates_dir.iterdir()):
        if not f.name.endswith(".md"):
            continue
        text = f.read_text(encoding="utf-8-sig")
        fm, _ = _parse_frontmatter(text)
        result.append({
            "name": f.stem,
            "filename": f.name,
            "frontmatter_keys": list(fm.keys()) if fm else [],
        })
    return _json_dumps(result, indent=2, ensure_ascii=False)


@mcp.tool()
def get_session_state(project: str | None = None) -> str:
    """Extract resume state from the latest session log.

    Returns the 'State for resume' and 'Pending' sections from the most recent
    session log, optionally filtered to a specific project. This is what /resume
    loads to recover context across sessions.

    Args:
        project: filter to this project's logs (e.g. "ai-vault", "my-project").
                 Omit to get the globally latest log.
    """
    index.reload()
    candidates: list[tuple[str, str]] = []  # (updated, rel)

    for rel in index.files:
        if not rel.endswith(".md"):
            continue
        parts = rel.split("/")
        # Session logs live in <area>/<project>/logs/ or root logs/
        is_project_log = len(parts) >= 4 and parts[2] == "logs"
        is_root_log = len(parts) == 2 and parts[0] == "logs"
        if not (is_project_log or is_root_log):
            continue
        if project and is_project_log and parts[1] != project:
            continue
        # Skip auto-logs (stubs)
        basename = parts[-1]
        if basename.startswith(("auto-",)):
            continue

        abs_path = vault_root / rel
        try:
            text = abs_path.read_text(encoding="utf-8-sig")
        except OSError:
            continue
        fm, _ = _parse_frontmatter(text)
        if fm and str(fm.get("type", "")) == "log":
            candidates.append((str(fm.get("updated", "")), rel))

    if not candidates:
        return _json_dumps({"error": "no session logs found", "project": project})

    candidates.sort(reverse=True)
    latest_rel = candidates[0][1]
    text = (vault_root / latest_rel).read_text(encoding="utf-8-sig")
    _, body = _parse_frontmatter(text)

    # Extract State for resume and Pending sections
    state_section = ""
    pending_section = ""
    current_section = None
    lines = body.splitlines()
    buffer: list[str] = []

    for line in lines:
        stripped = line.strip().lower()
        if stripped.startswith("## "):
            if current_section == "state":
                state_section = "\n".join(buffer).strip()
            elif current_section == "pending":
                pending_section = "\n".join(buffer).strip()
            buffer.clear()
            if "state for resume" in stripped:
                current_section = "state"
            elif stripped == "## pending":
                current_section = "pending"
            else:
                current_section = None
        elif current_section:
            buffer.append(line)

    # Flush last section
    if current_section == "state":
        state_section = "\n".join(buffer).strip()
    elif current_section == "pending":
        pending_section = "\n".join(buffer).strip()

    return _json_dumps({
        "log_path": latest_rel,
        "updated": candidates[0][0],
        "state_for_resume": state_section,
        "pending": pending_section,
    }, indent=2, ensure_ascii=False)


@mcp.tool()
def list_templates() -> str:
    """List available note templates with their expected frontmatter fields.

    Templates live in templates/ and define the structure for decisions, features,
    session logs, permanent notes, etc. Use create_note_from_template to create
    a note from one.
    """
    templates_dir = vault_root / "templates"
    if not templates_dir.is_dir():
        return _json_dumps({"error": "templates directory not found"})

    result = []
    for f in sorted(templates_dir.iterdir()):
        if not f.name.endswith(".md"):
            continue
        text = f.read_text(encoding="utf-8-sig")
        fm, body = _parse_frontmatter(text)
        # Extract placeholder variables like {{variable}}
        placeholders = list(set(re.findall(r"\{\{(\w+)\}\}", text)))
        result.append({
            "name": f.stem,
            "filename": f.name,
            "frontmatter": fm,
            "placeholders": placeholders,
        })
    return _json_dumps(result, indent=2, ensure_ascii=False)


@mcp.tool()
def create_note_from_template(
    template_name: str,
    path: str,
    variables: dict[str, str],
) -> str:
    """Create a new note from a template, substituting {{placeholders}}.

    The template's frontmatter and body are rendered with the provided variables.
    Missing variables are left as-is. The created/updated dates default to today
    unless overridden in variables.

    Args:
        template_name: template filename without .md (e.g. "decision-note", "session-log")
        path: relative path within the vault for the new note
        variables: dict of placeholder substitutions (e.g. {"project": "my-app", "area": "personal"})
    """
    template_path = vault_root / "templates" / f"{template_name}.md"
    if not template_path.exists():
        available = [f.stem for f in (vault_root / "templates").iterdir() if f.suffix == ".md"]
        return _json_dumps({"error": f"template not found: {template_name}", "available": available})

    text = template_path.read_text(encoding="utf-8-sig")

    # Substitute {{placeholders}}
    rendered = text
    for key, value in variables.items():
        rendered = rendered.replace(f"{{{{{key}}}}}", str(value))

    # Ensure date defaults
    today = _today()
    rendered = rendered.replace("{{date}}", today)

    abs_path = vault_root / path
    if abs_path.exists():
        return _json_dumps({"error": "file already exists", "path": path})

    abs_path.parent.mkdir(parents=True, exist_ok=True)
    abs_path.write_text(rendered, encoding="utf-8")
    index.reload()

    return _json_dumps({"created": path, "template": template_name}, indent=2)


@mcp.tool()
def graph_neighbors(path: str, depth: int = 1) -> str:
    """Traverse the wikilink graph around a note.

    Returns outbound links (notes this one links to) and inbound links
    (notes linking to this one), optionally recursing to the given depth.

    Args:
        path: relative path or wikilink target of the starting note
        depth: traversal depth (1 = direct neighbors only, max 3)
    """
    index.reload()
    depth = min(max(1, depth), 3)

    # Resolve to canonical path
    abs_path = vault_root / path
    if abs_path.exists():
        canonical = path
    else:
        matches = index.resolve_wikilink(path)
        if len(matches) == 1:
            canonical = matches[0]
        else:
            return _json_dumps({"error": "not_found or ambiguous", "path": path, "matches": matches})

    def get_outbound(rel: str) -> list[str]:
        """Return resolved file paths that rel links to."""
        try:
            text = (vault_root / rel).read_text(encoding="utf-8-sig")
        except OSError:
            return []
        targets = set()
        for m in WIKILINK_RE.finditer(text):
            target = m.group(1).strip()
            resolved = index.resolve_wikilink(target)
            for r in resolved:
                if r != rel:
                    targets.add(r)
        return list(targets)

    def get_inbound(rel: str) -> list[str]:
        """Return files that link to rel."""
        stem_lower = rel.rsplit("/", 1)[-1].removesuffix(".md").lower()
        rel_lower = rel.lower()
        result = []
        for f in index.files:
            if not index.is_note(f) or f == rel:
                continue
            try:
                text = (vault_root / f).read_text(encoding="utf-8-sig")
            except OSError:
                continue
            for m in WIKILINK_RE.finditer(text):
                t = m.group(1).strip().lower().replace("\\", "/")
                if t == rel_lower or t == stem_lower:
                    result.append(f)
                    break
        return result

    visited_out: set[str] = set()
    visited_in: set[str] = set()
    frontier_out = {canonical}
    frontier_in = {canonical}

    outbound_all: list[dict[str, Any]] = []
    inbound_all: list[dict[str, Any]] = []

    for d in range(depth):
        next_out: set[str] = set()
        for node in frontier_out:
            if node in visited_out:
                continue
            visited_out.add(node)
            for neighbor in get_outbound(node):
                if neighbor not in visited_out:
                    outbound_all.append({"from": node, "to": neighbor, "depth": d + 1})
                    next_out.add(neighbor)
        frontier_out = next_out

        next_in: set[str] = set()
        for node in frontier_in:
            if node in visited_in:
                continue
            visited_in.add(node)
            for neighbor in get_inbound(node):
                if neighbor not in visited_in:
                    inbound_all.append({"from": neighbor, "to": node, "depth": d + 1})
                    next_in.add(neighbor)
        frontier_in = next_in

    return _json_dumps({
        "note": canonical,
        "depth": depth,
        "outbound": outbound_all,
        "inbound": inbound_all,
        "outbound_count": len(outbound_all),
        "inbound_count": len(inbound_all),
    }, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AI Vault MCP Server")
    parser.add_argument("--sse", action="store_true", help="Use SSE transport instead of stdio")
    parser.add_argument("--port", type=int, default=8765, help="SSE port (default: 8765)")
    args = parser.parse_args()

    if args.sse:
        mcp.run(transport="sse", host="0.0.0.0", port=args.port)
    else:
        mcp.run(transport="stdio")