#!/usr/bin/env python3
"""Claude Code hooks for the vault.

    python vault_hook.py session-start   # SessionStart: inject project memory
    python vault_hook.py session-end     # SessionEnd: write an auto-log stub
    python vault_hook.py install         # register both in ~/.claude/settings.json
    python vault_hook.py uninstall       # remove them again

Both read the hook input JSON on stdin and always exit 0: a broken hook must
never block a session. The vault is the folder that holds this script's
`hooks/` folder, so no VAULT_DIR is needed. Standard library only.

Project detection mirrors the bash block in commands/resume.md and
commands/save.md: work/<repo>, personal/<repo>, then a `repos:` list in a
project's CLAUDE.md, then a legacy folder at the vault root. Keep them in step.
"""
import datetime
import json
import os
import re
import subprocess
import sys

VAULT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_CONTEXT_CHARS = 9000   # cap on what SessionStart injects
MAX_MEMORY_LINES = 160     # cap on the project CLAUDE.md part
MIN_PROMPTS = 2            # sessions shorter than this leave no auto-log


def read(path):
    with open(path, encoding="utf-8-sig") as handle:
        return handle.read()


def same_path(a, b):
    try:
        return os.path.samefile(a, b)
    except OSError:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def git_root(cwd):
    try:
        out = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, timeout=5)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return cwd


def split_frontmatter(text):
    """Return (dict of top-level keys, body)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    fm, key = {}, None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return fm, "\n".join(lines[i + 1:])
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", lines[i])
        if m:
            key = m.group(1)
            fm[key] = m.group(2).strip().strip("\"'")
        elif key and re.match(r"^\s+-\s+\S", lines[i]):
            fm[key] = (fm[key] + ", " if fm[key] else "") + lines[i].split("-", 1)[1].strip()
    return {}, text


def detect(cwd):
    """Return (project name, area or '', project dir or '', logs dir)."""
    root = git_root(cwd)
    project = os.path.basename(os.path.normpath(root))
    area = pdir = ""
    for candidate in ("work", "personal"):
        path = os.path.join(VAULT, candidate, project)
        if os.path.isdir(path):
            area, pdir = candidate, path
            break
    if not pdir:
        for candidate in ("work", "personal"):
            base = os.path.join(VAULT, candidate)
            if not os.path.isdir(base):
                continue
            for name in sorted(os.listdir(base)):
                memory = os.path.join(base, name, "CLAUDE.md")
                if not os.path.isfile(memory):
                    continue
                repos = split_frontmatter(read(memory))[0].get("repos", "")
                names = [r.strip().strip("\"'").lower() for r in repos.strip("[]").split(",")]
                if project.lower() in names:
                    area, pdir, project = candidate, os.path.join(base, name), name
                    break
            if pdir:
                break
    if not pdir and not same_path(root, VAULT) and os.path.isdir(os.path.join(VAULT, project)):
        pdir = os.path.join(VAULT, project)
    logs = os.path.join(pdir, "logs") if pdir else os.path.join(VAULT, "logs")
    return project, area, pdir, logs


def is_auto(fm):
    return "auto-log" in fm.get("tags", "")


def section(body, heading):
    """Text under `## heading` up to the next `## `, or ''."""
    m = re.search(r"^## %s[ \t]*\n(.*?)(?=^## |\Z)" % re.escape(heading), body, re.M | re.S)
    return m.group(1).strip() if m else ""


def project_logs(logs, project, shared):
    """Newest-first list of (name, frontmatter, body) for this project's logs."""
    if not os.path.isdir(logs):
        return []
    found = []
    for name in os.listdir(logs):
        if not name.endswith(".md"):
            continue
        try:
            fm, body = split_frontmatter(read(os.path.join(logs, name)))
        except (OSError, UnicodeDecodeError):
            continue
        if shared:  # vault-level logs/ holds every project: keep only ours
            tagged = project.lower() in [t.strip().lower() for t in fm.get("tags", "").strip("[]").split(",")]
            if fm.get("project", "").lower() != project.lower() and not tagged:
                continue
        found.append((name, fm, body))
    return sorted(found, key=lambda item: item[0], reverse=True)


# --------------------------------------------------------------------------
# SessionStart
# --------------------------------------------------------------------------

def session_start(data):
    if data.get("source", "startup") == "resume":
        return  # a resumed transcript already carries the earlier injection
    cwd = data.get("cwd") or os.getcwd()
    project, area, pdir, logs = detect(cwd)
    rel = lambda p: os.path.relpath(p, VAULT).replace(os.sep, "/")
    out = ["# Vault memory (injected by the ai-vault SessionStart hook)",
           "Vault: %s" % VAULT.replace(os.sep, "/")]

    if same_path(git_root(cwd), VAULT):
        out.append("This session is inside the vault itself. Read `CLAUDE.md` for the note rules and "
                   "`index.md` for the map. Run `python scripts/lint-vault.py` before committing notes.")
    elif pdir:
        out.append("Project: %s (%s) at `%s/`" % (project, area or "legacy", rel(pdir)))
        memory = os.path.join(pdir, "CLAUDE.md")
        if os.path.isfile(memory):
            body = split_frontmatter(read(memory))[1].strip().splitlines()
            cut = len(body) > MAX_MEMORY_LINES
            out += ["", "## Project memory (`%s`)" % rel(memory)] + body[:MAX_MEMORY_LINES]
            if cut:
                out.append("... (%d more lines in the file)" % (len(body) - MAX_MEMORY_LINES))
        decisions = os.path.join(pdir, "architecture", "decisions")
        if os.path.isdir(decisions):
            recent = []
            for name in sorted((n for n in os.listdir(decisions) if n.endswith(".md")), reverse=True):
                fm = split_frontmatter(read(os.path.join(decisions, name)))[0]
                if fm.get("status") != "archived":
                    recent.append("- %s: %s" % (name[:-3], fm.get("title", "")))
                if len(recent) == 3:
                    break
            if recent:
                out += ["", "## Recent decisions (`%s/`, one note each)" % rel(decisions)] + recent
        if os.path.isfile(os.path.join(pdir, "_moc.md")):
            out += ["", "Map of this project's notes: `%s/_moc.md`" % rel(pdir)]
    else:
        out.append("Project: %s has no folder in the vault yet. Its session logs go to `logs/`." % project)

    entries = project_logs(logs, project, shared=not pdir)
    rich = [e for e in entries if not is_auto(e[1])]
    if rich:
        name, fm, body = rich[0]
        out += ["", "## Last saved session: `%s/%s`" % (rel(logs), name),
                "%s (%s)" % (fm.get("title", name), fm.get("created", "?"))]
        for heading in ("State for resume", "Pending"):
            text = section(body, heading)
            if text:
                out += ["", "### %s" % heading, text]
        newer = [e for e in entries if is_auto(e[1]) and e[0] > name]
        if newer:
            out += ["", "Since then: %d session(s) with no saved log (auto-logs only)." % len(newer)]
        out += ["", "Pending items are a snapshot from that date; check before acting on them."]
    elif entries:
        out += ["", "No saved session log yet; %d auto-log(s) only." % len(entries)]

    out += ["", "This covers what `/resume` loads for the latest session. Run `/resume` only for older "
                "logs, decisions or a keyword search. `/save` writes the session log, `/sync` pushes."]
    text = "\n".join(out)
    if len(text) > MAX_CONTEXT_CHARS:
        text = text[:MAX_CONTEXT_CHARS] + "\n... (truncated; read the files above for the rest)"
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))


# --------------------------------------------------------------------------
# SessionEnd
# --------------------------------------------------------------------------

def parse_time(value):
    try:
        return datetime.datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone()
    except (AttributeError, ValueError):
        return None


def transcript_stats(path):
    stats = {"prompts": 0, "turns": 0, "tools": {}, "files": [], "first": None, "last": None,
             "branch": "", "title": "", "saved": False}
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            kind = entry.get("type")
            if kind == "custom-title":
                stats["title"] = entry.get("customTitle") or entry.get("title") or stats["title"]
            if kind not in ("user", "assistant") or entry.get("isSidechain"):
                continue
            when = parse_time(entry.get("timestamp"))
            if when:
                stats["first"] = stats["first"] or when
                stats["last"] = when
            stats["branch"] = entry.get("gitBranch") or stats["branch"]
            content = (entry.get("message") or {}).get("content")
            if kind == "user":
                typed = isinstance(content, str) or any(
                    isinstance(b, dict) and b.get("type") == "text" for b in content or [])
                if typed and not entry.get("isMeta"):
                    stats["prompts"] += 1
                continue
            stats["turns"] += 1
            for block in content if isinstance(content, list) else []:
                if not isinstance(block, dict) or block.get("type") != "tool_use":
                    continue
                name = block.get("name", "?")
                stats["tools"][name] = stats["tools"].get(name, 0) + 1
                target = (block.get("input") or {}).get("file_path")
                if name in ("Write", "Edit", "NotebookEdit") and target:
                    if target not in stats["files"]:
                        stats["files"].append(target)
                    inside = os.path.normcase(os.path.abspath(target)).startswith(os.path.normcase(VAULT))
                    in_logs = os.sep + "logs" + os.sep in os.path.normcase(os.path.abspath(target))
                    if name == "Write" and inside and in_logs:
                        stats["saved"] = True  # /save already wrote a rich log
    return stats


def session_end(data):
    transcript = data.get("transcript_path")
    if not transcript or not os.path.isfile(transcript):
        return
    stats = transcript_stats(transcript)
    if stats["saved"] or (stats["prompts"] < MIN_PROMPTS and not stats["files"]):
        return
    cwd = data.get("cwd") or os.getcwd()
    project, area, pdir, logs = detect(cwd)
    end = stats["last"] or datetime.datetime.now().astimezone()
    start = stats["first"] or end
    session = (data.get("session_id") or "unknown")[:8]
    minutes = max(0, int((end - start).total_seconds() // 60))
    duration = ("%dh %02dm" % divmod(minutes, 60)) if minutes >= 60 else "%dm" % minutes
    tools = sorted(stats["tools"].items(), key=lambda item: -item[1])
    root = git_root(cwd)

    def short(path):
        try:
            relative = os.path.relpath(path, root)
        except ValueError:
            return path.replace(os.sep, "/")
        return (path if relative.startswith("..") else relative).replace(os.sep, "/")

    title = "Auto-log: %s, %s %s" % (project, start.strftime("%Y-%m-%d"), start.strftime("%H:%M"))
    links = ["[[index]]"]
    if pdir and os.path.isfile(os.path.join(pdir, "_moc.md")):
        links.append("[[%s/_moc|%s]]" % (os.path.relpath(pdir, VAULT).replace(os.sep, "/"), project))
    lines = ["---", "title: \"%s\"" % title, "tags:", "  - session-log", "  - auto-log", "  - %s" % project,
             "created: %s" % start.strftime("%Y-%m-%d"), "updated: %s" % end.strftime("%Y-%m-%d"),
             "status: completed", "type: log", "project: %s" % project]
    if area:
        lines.append("area: %s" % area)
    lines += ["---", "",
              "Written by the SessionEnd hook because the session ended without `/save`. "
              "It records that the session happened, not what was decided. " + " ".join(links), "",
              "## Stats",
              "- Session: %s, ended by: %s" % (session, data.get("reason", "unknown")),
              "- Time: %s to %s (%s)" % (start.strftime("%Y-%m-%d %H:%M"), end.strftime("%H:%M"), duration),
              "- Prompts: %d, assistant turns: %d, tool calls: %d" % (
                  stats["prompts"], stats["turns"], sum(stats["tools"].values())),
              "- Tools: %s" % (", ".join("%s %d" % t for t in tools[:8]) or "none"),
              "- Repo: `%s`, branch: %s" % (root.replace(os.sep, "/"), stats["branch"] or "unknown")]
    if stats["title"]:
        lines.append("- Session title: %s" % stats["title"].replace("\n", " ")[:120])
    lines += ["", "## Files edited (%d)" % len(stats["files"])]
    lines += ["- `%s`" % short(p) for p in stats["files"][:25]] or ["None."]
    if len(stats["files"]) > 25:
        lines.append("- ... and %d more" % (len(stats["files"]) - 25))

    os.makedirs(logs, exist_ok=True)
    # One file per session: a session that ends twice (clear, then exit) updates its own stub.
    target = os.path.join(logs, "%s-auto-%s.md" % (start.strftime("%Y-%m-%d"), session))
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")


# --------------------------------------------------------------------------
# install / uninstall: register the hooks in ~/.claude/settings.json
# --------------------------------------------------------------------------

def configure(install):
    path = os.path.join(os.path.expanduser("~"), ".claude", "settings.json")
    settings = json.loads(read(path)) if os.path.isfile(path) else {}
    hooks = settings.setdefault("hooks", {})
    script = os.path.abspath(__file__).replace(os.sep, "/")
    python = "python" if os.name == "nt" else "python3"
    wanted = {"SessionStart": ("session-start", "startup|clear|compact"), "SessionEnd": ("session-end", None)}
    for event, (mode, matcher) in wanted.items():
        # Drop any earlier registration of this script (from any vault location), keep everything else.
        kept = []
        for group in hooks.get(event, []):
            inner = [h for h in group.get("hooks", [])
                     if "vault_hook.py" not in (h.get("command", "") + " ".join(h.get("args", [])))]
            if inner:
                kept.append(dict(group, hooks=inner))
        if install:
            group = {"hooks": [{"type": "command", "command": python, "args": [script, mode], "timeout": 15}]}
            if matcher:
                group["matcher"] = matcher
            kept.append(group)
        if kept:
            hooks[event] = kept
        else:
            hooks.pop(event, None)
    if not hooks:
        settings.pop("hooks", None)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.isfile(path):
        with open(path + ".bak", "w", encoding="utf-8", newline="\n") as handle:
            handle.write(read(path))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(settings, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    print("%s vault hooks in %s (backup: settings.json.bak)" % ("Installed" if install else "Removed", path))


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ("install", "uninstall"):
        configure(sys.argv[1] == "install")
        return 0
    try:
        raw = sys.stdin.read()
        data = json.loads(raw) if raw.strip() else {}
        mode = sys.argv[1] if len(sys.argv) > 1 else ""
        if mode == "session-start":
            session_start(data)
        elif mode == "session-end":
            session_end(data)
    except Exception as error:  # never block a session
        if os.environ.get("VAULT_HOOK_DEBUG"):
            raise
        sys.stderr.write("vault_hook: %s\n" % error)
    return 0


if __name__ == "__main__":
    sys.exit(main())
