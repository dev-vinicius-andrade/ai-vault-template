#!/usr/bin/env python3
"""Extract structured context from Claude Code JSONL transcripts or
claude.ai web exports into Obsidian notes under chats/code/ or chats/web/.

Usage:
    python import-chat.py code [--session ID] [--project NAME] [--list]
    python import-chat.py web  <file.json|file.md>

Outputs one markdown note per session with YAML frontmatter, linked into
the vault graph via _moc.md and index.md. Standard library only.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

VAULT = os.environ.get("VAULT_DIR", os.path.expanduser("~/vault"))


def git_root(cwd):
    try:
        out = subprocess.run(
            ["git", "-C", cwd, "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, timeout=5,
        )
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return cwd


def detect_project(cwd):
    """Return (project, area, project_dir) matching vault conventions."""
    root = git_root(cwd)
    name = os.path.basename(os.path.normpath(root))
    for area in ("work", "personal"):
        pdir = os.path.join(VAULT, area, name)
        if os.path.isdir(pdir):
            return name, area, pdir
    # Check repos: frontmatter
    for area in ("work", "personal"):
        base = os.path.join(VAULT, area)
        if not os.path.isdir(base):
            continue
        for entry in os.listdir(base):
            claude_md = os.path.join(base, entry, "CLAUDE.md")
            if not os.path.isfile(claude_md):
                continue
            try:
                with open(claude_md, encoding="utf-8-sig") as f:
                    text = f.read()
                m = re.search(r"^repos:\s*\[([^\]]*)\]", text, re.MULTILINE)
                if m:
                    repos = [r.strip().strip("\"'") for r in m.group(1).split(",")]
                    if name.lower() in [r.lower() for r in repos]:
                        return entry, area, os.path.join(base, entry)
            except OSError:
                pass
    return name, "", ""


def kebab(text):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:80] or "untitled"


def today():
    return datetime.date.today().isoformat()


# ---------------------------------------------------------------------------
# Claude Code JSONL extraction
# ---------------------------------------------------------------------------

def list_sessions(project_dir=None):
    """List available session JSONL files, optionally filtered by project path."""
    projects_root = os.path.expanduser("~/.claude/projects")
    results = []
    if not os.path.isdir(projects_root):
        return results
    for dirpath, _, filenames in os.walk(projects_root):
        for fn in filenames:
            if not fn.endswith(".jsonl"):
                continue
            full = os.path.join(dirpath, fn)
            sid = fn.replace(".jsonl", "")
            # Extract title and last prompt
            title, prompt, ts = "", "", ""
            try:
                with open(full, encoding="utf-8-sig") as f:
                    for line in f:
                        try:
                            obj = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        t = obj.get("type")
                        if t == "ai-title":
                            title = obj.get("aiTitle", "")
                        elif t == "last-prompt":
                            prompt = obj.get("lastPrompt", "")
                        elif t == "user":
                            msg = obj.get("message", {})
                            ts = obj.get("timestamp", "")
                            if not isinstance(msg.get("content"), str):
                                continue
                            if not prompt and not obj.get("isMeta"):
                                prompt = msg["content"][:120]
            except OSError:
                pass
            results.append({
                "session_id": sid,
                "file": full,
                "title": title or prompt[:60] or sid[:12],
                "timestamp": ts,
                "project_path": os.path.dirname(full),
            })
    results.sort(key=lambda r: r["timestamp"] or "", reverse=True)
    return results


def extract_code_session(session_file, project_name="", area=""):
    """Parse a JSONL transcript into structured context dict."""
    title = ""
    user_messages = []
    assistant_texts = []
    tools_used = set()
    files_touched = set()
    decisions = []
    first_ts = last_ts = ""

    with open(session_file, encoding="utf-8-sig") as f:
        for line in f:
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            t = obj.get("type")
            ts = obj.get("timestamp", "")
            if ts:
                if not first_ts:
                    first_ts = ts
                last_ts = ts

            if t == "ai-title":
                title = obj.get("aiTitle", "")
            elif t == "user":
                msg = obj.get("message", {})
                content = msg.get("content", "")
                if isinstance(content, str) and not obj.get("isMeta"):
                    user_messages.append(content.strip())
                elif isinstance(content, list):
                    for block in content:
                        if block.get("type") == "tool_result":
                            pass  # skip tool results for context summary
            elif t == "assistant":
                msg = obj.get("message", {})
                content = msg.get("content", [])
                if isinstance(content, list):
                    for block in content:
                        if block.get("type") == "text":
                            text = block.get("text", "").strip()
                            if text:
                                assistant_texts.append(text)
                        elif block.get("type") == "tool_use":
                            name = block.get("name", "")
                            tools_used.add(name)
                            inp = block.get("input", {})
                            # Track files touched (only real paths from Read/Write/Edit)
                            for key in ("file_path", "path"):
                                val = inp.get(key, "")
                                if isinstance(val, str) and val.startswith("/"):
                                    files_touched.add(val)
            elif t == "tools-used":
                for tool in obj.get("tools", []):
                    tools_used.add(tool)

    # Build structured context
    # Extract key decisions/patterns from assistant text
    key_insights = []
    for text in assistant_texts:
        # Look for decision-like patterns
        for pattern in [r"(?:decided to|decision:|chose to|going with)\s+(.+?)(?:\.|$)",
                        r"(?:important:|note:|warning:)\s+(.+?)(?:\.|$)"]:
            for m in re.finditer(pattern, text, re.IGNORECASE):
                insight = m.group(1).strip()[:200]
                if len(insight) > 20 and insight not in key_insights:
                    key_insights.append(insight)

    return {
        "title": title or (user_messages[0][:60] if user_messages else "Untitled session"),
        "source": "claude-code",
        "project": project_name,
        "area": area,
        "date_started": first_ts[:10] if first_ts else today(),
        "date_ended": last_ts[:10] if last_ts else today(),
        "user_prompts": user_messages[-10:],  # last 10 prompts
        "key_insights": key_insights[:10],
        "tools_used": sorted(tools_used),
        "files_touched": sorted(files_touched)[:20],
        "session_id": os.path.basename(session_file).replace(".jsonl", ""),
    }


# ---------------------------------------------------------------------------
# Claude Web export parsing
# ---------------------------------------------------------------------------

def parse_web_export(filepath):
    """Parse a claude.ai export (JSON or markdown) into structured context."""
    ext = os.path.splitext(filepath)[1].lower()
    title = os.path.splitext(os.path.basename(filepath))[0]

    if ext == ".json":
        with open(filepath, encoding="utf-8-sig") as f:
            data = json.load(f)
        # claude.ai exports vary; handle common shapes
        messages = []
        if isinstance(data, list):
            messages = data
        elif isinstance(data, dict):
            messages = data.get("messages", data.get("conversation", []))
            title = data.get("title", data.get("name", title))

        user_msgs = []
        assistant_msgs = []
        for msg in messages:
            role = msg.get("role", msg.get("sender", ""))
            content = msg.get("content", msg.get("text", msg.get("message", "")))
            if isinstance(content, list):
                content = " ".join(
                    b.get("text", "") for b in content if isinstance(b, dict)
                )
            if role in ("user", "human"):
                user_msgs.append(str(content).strip())
            elif role in ("assistant", "ai", "claude"):
                assistant_msgs.append(str(content).strip())

        return {
            "title": title,
            "source": "claude-web",
            "project": "",
            "area": "",
            "date_started": today(),
            "date_ended": today(),
            "user_prompts": user_msgs[-10:],
            "key_insights": [],
            "tools_used": [],
            "files_touched": [],
            "raw_assistant_summary": "\n\n".join(assistant_msgs[-5:])[:3000],
        }
    else:
        # Markdown or plain text
        with open(filepath, encoding="utf-8-sig") as f:
            text = f.read()
        return {
            "title": title,
            "source": "claude-web",
            "project": "",
            "area": "",
            "date_started": today(),
            "date_ended": today(),
            "user_prompts": [],
            "key_insights": [],
            "tools_used": [],
            "files_touched": [],
            "raw_content": text[:5000],
        }


# ---------------------------------------------------------------------------
# Note generation
# ---------------------------------------------------------------------------

def render_note(ctx):
    """Render a context dict into an Obsidian markdown note string."""
    tags = ["chat-import", ctx["source"]]
    if ctx.get("project"):
        tags.append(ctx["project"])

    lines = [
        "---",
        f'title: "{ctx["title"]}"',
        f"tags: [{', '.join(tags)}]",
        f"created: {ctx['date_started']}",
        f"updated: {today()}",
        "status: active",
        "type: log",
        f"project: {ctx.get('project', 'none')}",
        f"area: {ctx.get('area', 'general')}",
        f"source: {ctx['source']}",
        f"session-id: {ctx.get('session_id', 'n/a')}",
        "---",
        "",
        f"# {ctx['title']}",
        "",
    ]

    if ctx.get("user_prompts"):
        lines.append("## User prompts")
        for p in ctx["user_prompts"]:
            lines.append(f"- {p[:300]}")
        lines.append("")

    if ctx.get("key_insights"):
        lines.append("## Key insights")
        for ins in ctx["key_insights"]:
            lines.append(f"- {ins}")
        lines.append("")

    if ctx.get("tools_used"):
        lines.append("## Tools used")
        lines.append(", ".join(f"`{t}`" for t in ctx["tools_used"]))
        lines.append("")

    if ctx.get("files_touched"):
        lines.append("## Files touched")
        for fp in ctx["files_touched"]:
            lines.append(f"- `{fp}`")
        lines.append("")

    if ctx.get("raw_assistant_summary"):
        lines.append("## Assistant summary")
        lines.append(ctx["raw_assistant_summary"])
        lines.append("")

    if ctx.get("raw_content"):
        lines.append("## Content")
        lines.append(ctx["raw_content"])
        lines.append("")

    # Cross-links placeholder
    lines.append("## Related")
    if ctx.get("project"):
        lines.append(f"- [[{ctx['area']}/{ctx['project']}/_moc|{ctx['project']}]]")
    lines.append("")

    return "\n".join(lines)


def save_note(content, ctx, subdir):
    """Write note to chats/<subdir>/ and return the path."""
    folder = os.path.join(VAULT, "chats", subdir)
    if ctx.get("project"):
        folder = os.path.join(folder, ctx["project"])
    os.makedirs(folder, exist_ok=True)

    filename = f"{ctx['date_started']}-{kebab(ctx['title'])}.md"
    path = os.path.join(folder, filename)
    # Avoid overwrite
    if os.path.exists(path):
        i = 1
        while os.path.exists(path):
            filename = f"{ctx['date_started']}-{kebab(ctx['title'])}-{i}.md"
            path = os.path.join(folder, filename)
            i += 1

    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path


def link_to_graph(note_path, ctx):
    """Add the note to index.md and project _moc.md if applicable."""
    rel = os.path.relpath(note_path, VAULT)
    wikilink = f"[[{rel}|{ctx['title']}]]"

    # Add to index.md under chats section
    index_path = os.path.join(VAULT, "index.md")
    if os.path.isfile(index_path):
        with open(index_path, encoding="utf-8-sig") as f:
            text = f.read()
        marker = "## Imported chats"
        if marker not in text:
            text += f"\n\n{marker}\n"
        if wikilink not in text:
            text = text.replace(marker, f"{marker}\n- {wikilink}", 1)
            with open(index_path, "w", encoding="utf-8") as f:
                f.write(text)

    # Add to project _moc.md if project exists
    if ctx.get("project") and ctx.get("area"):
        moc = os.path.join(VAULT, ctx["area"], ctx["project"], "_moc.md")
        if os.path.isfile(moc):
            with open(moc, encoding="utf-8-sig") as f:
                text = f.read()
            section = "## Chat imports"
            if section not in text:
                text += f"\n\n{section}\n"
            if wikilink not in text:
                text = text.replace(section, f"{section}\n- {wikilink}", 1)
                with open(moc, "w", encoding="utf-8") as f:
                    f.write(text)


# ---------------------------------------------------------------------------
# Export: vault note → portable context brief or JSONL transcript
# ---------------------------------------------------------------------------

def parse_note_frontmatter(path):
    """Read an Obsidian note and return (frontmatter dict, body string)."""
    with open(path, encoding="utf-8-sig") as f:
        text = f.read()
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    fm, key = {}, None
    end = len(lines)
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", lines[i])
        if m:
            key = m.group(1)
            fm[key] = m.group(2).strip().strip("\"'")
        elif key and re.match(r"^\s+-\s+\S", lines[i]):
            fm[key] = (fm[key] + ", " if fm[key] else "") + lines[i].split("-", 1)[1].strip()
    body = "\n".join(lines[end + 1:])
    return fm, body


def extract_section(body, heading):
    """Return the text between ## heading and the next ## heading (or EOF)."""
    pattern = rf"^## {re.escape(heading)}\s*\n(.*?)(?=^## |\Z)"
    m = re.search(pattern, body, re.MULTILINE | re.DOTALL)
    return m.group(1).strip() if m else ""


def export_brief(note_path, output_path=None):
    """Generate a portable markdown context brief from a vault note."""
    fm, body = parse_note_frontmatter(note_path)
    title = fm.get("title", os.path.basename(note_path).replace(".md", ""))
    project = fm.get("project", "")
    area = fm.get("area", "")
    source = fm.get("source", "vault")
    date = fm.get("created", today())

    user_prompts = extract_section(body, "User prompts")
    key_insights = extract_section(body, "Key insights")
    tools_used = extract_section(body, "Tools used")
    files_touched = extract_section(body, "Files touched")
    assistant_summary = extract_section(body, "Assistant summary")
    content = extract_section(body, "Content")

    lines = [
        f"# Context Brief: {title}",
        "",
        f"**Project:** {project} ({area})  ",
        f"**Source:** {source}  ",
        f"**Date:** {date}  ",
        "",
    ]

    if user_prompts:
        lines.append("## What was asked")
        lines.append(user_prompts)
        lines.append("")

    if key_insights:
        lines.append("## Key decisions & insights")
        lines.append(key_insights)
        lines.append("")

    if tools_used:
        lines.append("## Tools used")
        lines.append(tools_used)
        lines.append("")

    if files_touched:
        lines.append("## Files touched")
        lines.append(files_touched)
        lines.append("")

    if assistant_summary:
        lines.append("## Assistant summary")
        lines.append(assistant_summary)
        lines.append("")

    if content:
        lines.append("## Full content")
        lines.append(content)
        lines.append("")

    brief = "\n".join(lines)

    if output_path:
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(brief)
        return output_path
    # Default: write next to the source note with -brief suffix
    base, ext = os.path.splitext(note_path)
    out = f"{base}-brief{ext}"
    with open(out, "w", encoding="utf-8") as f:
        f.write(brief)
    return out


def export_jsonl(note_path, output_path=None):
    """Reconstruct a minimal Claude Code-compatible JSONL from a vault note.

    Produces synthetic user/assistant messages so a new session can load
    the context as prior conversation history. Not a full transcript replay,
    but enough for an agent to understand what happened.
    """
    fm, body = parse_note_frontmatter(note_path)
    title = fm.get("title", "Untitled")
    session_id = fm.get("session-id", "exported-" + kebab(title))
    ts = fm.get("created", today()) + "T00:00:00.000Z"

    user_prompts = extract_section(body, "User prompts")
    key_insights = extract_section(body, "Key insights")
    files_touched = extract_section(body, "Files touched")
    assistant_summary = extract_section(body, "Assistant summary")

    records = []
    # Session metadata
    records.append({"type": "mode", "mode": "normal", "sessionId": session_id})

    # Synthesize user messages from prompts
    prompt_lines = [l.strip("- ").strip() for l in user_prompts.splitlines() if l.strip().startswith("-")]
    for prompt in prompt_lines:
        records.append({
            "type": "user",
            "message": {"role": "user", "content": prompt},
            "uuid": str(hash(prompt) % 10**12),
            "timestamp": ts,
        })

    # Synthesize assistant summary
    summary_parts = []
    if key_insights:
        summary_parts.append("Key decisions:\n" + key_insights)
    if files_touched:
        summary_parts.append("Files worked on:\n" + files_touched)
    if assistant_summary:
        summary_parts.append(assistant_summary)
    if summary_parts:
        records.append({
            "type": "assistant",
            "message": {"role": "assistant", "content": [{"type": "text", "text": "\n\n".join(summary_parts)}]},
            "uuid": str(hash(title) % 10**12),
            "timestamp": ts,
        })

    jsonl_content = "\n".join(json.dumps(r) for r in records) + "\n"

    if not output_path:
        base = os.path.splitext(note_path)[0]
        output_path = f"{base}.jsonl"
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(jsonl_content)
    return output_path


def find_chat_note(query):
    """Find a chat note by partial filename match under chats/."""
    chats_dir = os.path.join(VAULT, "chats")
    if not os.path.isdir(chats_dir):
        return None
    matches = []
    for dirpath, _, filenames in os.walk(chats_dir):
        for fn in filenames:
            if fn.endswith(".md") and query.lower() in fn.lower():
                matches.append(os.path.join(dirpath, fn))
    matches.sort()
    return matches[-1] if matches else None  # newest match


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Import/export chat context for the vault")
    sub = parser.add_subparsers(dest="mode")

    code_p = sub.add_parser("code", help="Import Claude Code session(s)")
    code_p.add_argument("--session", "-s", help="Session ID to import")
    code_p.add_argument("--project", "-p", help="Override project name")
    code_p.add_argument("--list", "-l", action="store_true", help="List available sessions")

    web_p = sub.add_parser("web", help="Import claude.ai export file")
    web_p.add_argument("file", help="Path to exported JSON or markdown")

    exp_p = sub.add_parser("export", help="Export a vault chat note")
    exp_p.add_argument("note", help="Note path or partial filename under chats/")
    exp_p.add_argument("--format", "-f", choices=["brief", "jsonl"], default="brief",
                       help="Output format (default: brief)")
    exp_p.add_argument("--output", "-o", help="Output file path (default: auto)")

    args = parser.parse_args()

    if args.mode == "code":
        sessions = list_sessions()
        if args.list:
            for s in sessions[:20]:
                print(f"  {s['session_id'][:12]}  {s['timestamp'][:10]}  {s['title'][:50]}")
            return
        if args.session:
            match = [s for s in sessions if s["session_id"].startswith(args.session)]
            if not match:
                print(f"No session matching '{args.session}'", file=sys.stderr)
                sys.exit(1)
            session = match[0]
        else:
            # Most recent session
            if not sessions:
                print("No Claude Code sessions found", file=sys.stderr)
                sys.exit(1)
            session = sessions[0]

        project = args.project or ""
        area = ""
        if not project:
            project, area, _ = detect_project(os.getcwd())

        ctx = extract_code_session(session["file"], project, area)
        content = render_note(ctx)
        path = save_note(content, ctx, "code")
        link_to_graph(path, ctx)
        print(f"Imported: {path}")

    elif args.mode == "web":
        if not os.path.isfile(args.file):
            print(f"File not found: {args.file}", file=sys.stderr)
            sys.exit(1)
        ctx = parse_web_export(args.file)
        project, area, _ = detect_project(os.getcwd())
        ctx["project"] = project
        ctx["area"] = area
        content = render_note(ctx)
        path = save_note(content, ctx, "web")
        link_to_graph(path, ctx)
        print(f"Imported: {path}")

    elif args.mode == "export":
        note_path = args.note
        if not os.path.isfile(note_path):
            note_path = find_chat_note(args.note)
        if not note_path or not os.path.isfile(note_path):
            print(f"No chat note matching '{args.note}'", file=sys.stderr)
            sys.exit(1)
        if args.format == "brief":
            out = export_brief(note_path, args.output)
        else:
            out = export_jsonl(note_path, args.output)
        print(f"Exported ({args.format}): {out}")

    else:
        parser.print_help()


if __name__ == "__main__":
    main()