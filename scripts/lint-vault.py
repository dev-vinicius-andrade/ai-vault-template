#!/usr/bin/env python3
"""Lint the vault against the rules in CLAUDE.md.

Usage:
    python scripts/lint-vault.py [--strict] [--github] [--quiet] [path ...]

Paths limit which notes are checked (links still resolve against the whole
vault). Exit code is 1 when there is at least one error, or one warning with
--strict. Standard library only.

Errors (fail the run):
    frontmatter   missing frontmatter block or a required key
    date          created/updated not YYYY-MM-DD, or updated before created
    value         status/type/area outside the allowed values
    area          area does not match the work/ or personal/ folder
    filename      not kebab-case
    md-link       markdown link to an internal note (use a wikilink)
    broken-link   wikilink that resolves to no file

Warnings (reported, fail only with --strict):
    few-links     fewer than 2 wikilinks in the note
    ambiguous     wikilink by name that matches more than one file
    optional-key  project or area missing from the frontmatter
    not-in-map    note missing from its project _moc.md or from index.md
    orphan        no other note links to this one
"""
import argparse
import os
import re
import sys

REQUIRED_KEYS = ["title", "tags", "created", "updated", "status", "type"]
OPTIONAL_KEYS = ["project", "area"]
ALLOWED = {
    "status": {"active", "draft", "archived", "completed", "permanent"},
    "type": {"permanent", "fleeting", "log", "feature", "decision", "concept"},
    "area": {"work", "personal"},
}
# Folders whose files are not notes (still valid link targets).
SKIP_DIRS = {".git", ".obsidian", ".github", "node_modules"}
NOT_NOTES = {"templates", "commands", "skill", "scripts", "hooks", "graphify", "chats", "bases", "mcp-server"}
ROOT_NOT_NOTES = {"README.md", "CLAUDE.md"}
# Filenames that are allowed to break kebab-case.
NAME_EXCEPTIONS = {"CLAUDE.md", "README.md", "_moc.md", "index.md"}
MIN_LINKS = 2

KEBAB = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*\.md$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
WIKILINK = re.compile(r"\[\[([^\]\|#\n]+)(?:#[^\]\|\n]*)?(?:\|[^\]\n]*)?\]\]")
MD_LINK = re.compile(r"(?<!\!)\[[^\]\n]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
FENCE = re.compile(r"^\s*(```|~~~)")
INLINE_CODE = re.compile(r"`[^`\n]*`")


def blank(match):
    return " " * len(match.group(0))


def strip_code(lines):
    """Blank out fenced and inline code, keeping line numbers and columns."""
    out, in_fence = [], False
    for line in lines:
        if FENCE.match(line):
            in_fence = not in_fence
            out.append("")
        elif in_fence:
            out.append("")
        else:
            out.append(INLINE_CODE.sub(blank, line))
    return out


def parse_frontmatter(lines):
    """Return (dict of top-level keys, index of the first body line) or (None, 0)."""
    if not lines or lines[0].strip() != "---":
        return None, 0
    fm, key = {}, None
    for i in range(1, len(lines)):
        line = lines[i]
        if line.strip() == "---":
            return fm, i + 1
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if m:
            key, value = m.group(1), m.group(2).strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            fm[key] = value
        elif key and re.match(r"^\s+-\s+\S", line):
            fm[key] = (fm[key] + ", " if fm[key] else "") + line.split("-", 1)[1].strip()
    return None, 0  # opening fence never closed


class Vault:
    def __init__(self, root):
        self.root = root
        self.files = []  # every file, as posix paths relative to root
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for name in sorted(filenames):
                rel = os.path.relpath(os.path.join(dirpath, name), root)
                self.files.append(rel.replace(os.sep, "/"))
        self.by_name = {}
        for rel in self.files:
            base = rel.rsplit("/", 1)[-1]
            for key in {base.lower(), base[:-3].lower() if base.endswith(".md") else base.lower()}:
                self.by_name.setdefault(key, []).append(rel)
        self.lower_paths = {f.lower() for f in self.files}

    def is_note(self, rel):
        parts = rel.split("/")
        if not rel.endswith(".md") or parts[0] in NOT_NOTES:
            return False
        return not (len(parts) == 1 and rel in ROOT_NOT_NOTES)

    def resolve(self, target):
        """Return the list of files a wikilink target can point to."""
        t = target.strip().lower().replace("\\", "/")
        if "/" not in t:
            return self.by_name.get(t, [])
        hits = [f for f in self.files
                if f.lower() in (t, t + ".md") or f.lower().endswith(("/" + t, "/" + t + ".md"))]
        return hits


def lint(vault, only):
    findings = []  # (path, line, level, rule, message)

    def add(path, line, level, rule, message):
        findings.append((path, line, level, rule, message))

    notes = [f for f in vault.files if vault.is_note(f)]
    links_from = {}
    inbound = set()  # files that at least one other note links to
    checked_count = 0
    auto_logs = set()
    for rel in notes:
        with open(os.path.join(vault.root, rel), encoding="utf-8-sig") as handle:
            lines = handle.read().splitlines()
        name = rel.rsplit("/", 1)[-1]
        parts = rel.split("/")
        checked = not only or any(rel == o or rel.startswith(o.rstrip("/") + "/") for o in only)

        fm, body_start = parse_frontmatter(lines)
        clean = strip_code(lines)
        targets = []
        for number, line in enumerate(clean, 1):
            for m in WIKILINK.finditer(line):
                targets.append((number, m.group(1).strip()))
        links_from[rel] = {t.lower() for _, t in targets}
        for target in {t for _, t in targets}:
            for hit in vault.resolve(target):
                if hit != rel:
                    inbound.add(hit)
        # Stubs written by the SessionEnd hook are not curated notes.
        if fm and "auto-log" in fm.get("tags", ""):
            auto_logs.add(rel)
        if not checked:
            continue
        checked_count += 1

        if name not in NAME_EXCEPTIONS and not KEBAB.match(name):
            add(rel, 1, "error", "filename", "filename is not kebab-case: %s" % name)

        if fm is None:
            add(rel, 1, "error", "frontmatter", "no YAML frontmatter block at the top of the file")
        else:
            for key in REQUIRED_KEYS:
                if not fm.get(key):
                    add(rel, 1, "error", "frontmatter", "missing or empty key: %s" % key)
            for key in OPTIONAL_KEYS:
                if not fm.get(key) and rel not in auto_logs:
                    add(rel, 1, "warning", "optional-key", "missing key: %s" % key)
            for key in ("created", "updated"):
                if fm.get(key) and not DATE.match(fm[key]):
                    add(rel, 1, "error", "date", "%s is not YYYY-MM-DD: %s" % (key, fm[key]))
            if all(DATE.match(fm.get(k, "")) for k in ("created", "updated")) and fm["updated"] < fm["created"]:
                add(rel, 1, "error", "date", "updated (%s) is before created (%s)" % (fm["updated"], fm["created"]))
            for key, allowed in ALLOWED.items():
                if fm.get(key) and fm[key] not in allowed:
                    add(rel, 1, "error", "value", "%s: %s is not one of %s" % (key, fm[key], ", ".join(sorted(allowed))))
            if parts[0] in ("work", "personal") and fm.get("area") and fm["area"] in ALLOWED["area"] and fm["area"] != parts[0]:
                add(rel, 1, "error", "area", "area is %s but the note is under %s/" % (fm["area"], parts[0]))

        for number, target in targets:
            hits = vault.resolve(target)
            if not hits:
                add(rel, number, "error", "broken-link", "[[%s]] resolves to no file" % target)
            elif len(hits) > 1 and "/" not in target:
                add(rel, number, "warning", "ambiguous", "[[%s]] matches %d files: %s" % (target, len(hits), ", ".join(hits)))
        if len(targets) < MIN_LINKS and rel not in auto_logs:
            add(rel, 1, "warning", "few-links", "%d wikilink(s), the rule asks for at least %d" % (len(targets), MIN_LINKS))

        for number, line in enumerate(clean, 1):
            for m in MD_LINK.finditer(line):
                url = m.group(1).split("#")[0]
                if "://" in url or url.startswith(("mailto:", "#")) or not url:
                    continue
                if url.lower().endswith(".md"):
                    add(rel, number, "error", "md-link", "markdown link to a note (%s); use a wikilink" % m.group(1))

    # Map coverage: notes should be listed in their project's _moc.md or in index.md.
    def listed(note, map_file):
        base = note.rsplit("/", 1)[-1][:-3].lower()
        wanted = {base, note[:-3].lower()}
        return bool(wanted & links_from.get(map_file, set()))

    for rel in notes:
        if only and not any(rel == o or rel.startswith(o.rstrip("/") + "/") for o in only):
            continue
        parts = rel.split("/")
        name = parts[-1]
        if name in NAME_EXCEPTIONS or rel in auto_logs:
            continue
        # Entry points and hook stubs are exempt; every other note needs a way in.
        if rel not in inbound:
            add(rel, 1, "warning", "orphan", "no other note links to this one")
        if parts[0] in ("work", "personal") and len(parts) >= 3:
            moc = "/".join(parts[:2]) + "/_moc.md"
            if moc in links_from and not listed(rel, moc):
                add(rel, 1, "warning", "not-in-map", "not listed in %s" % moc)
        elif parts[0] in ("permanent", "logs") and "index.md" in links_from and not listed(rel, "index.md"):
            add(rel, 1, "warning", "not-in-map", "not listed in index.md")
    return findings, checked_count


def main():
    parser = argparse.ArgumentParser(description="Lint the vault against the rules in CLAUDE.md.")
    parser.add_argument("paths", nargs="*", help="notes or folders to check (default: the whole vault)")
    parser.add_argument("--strict", action="store_true", help="warnings also fail the run")
    parser.add_argument("--github", action="store_true", help="also print GitHub Actions annotations")
    parser.add_argument("--quiet", action="store_true", help="print errors and the summary only")
    args = parser.parse_args()

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    only = [os.path.relpath(os.path.abspath(p), root).replace(os.sep, "/") for p in args.paths]
    findings, count = lint(Vault(root), only)
    findings.sort(key=lambda f: (f[2] != "error", f[0], f[1], f[3]))

    for path, line, level, rule, message in findings:
        if args.quiet and level != "error":
            continue
        print("%s:%d: %s: %s: %s" % (path, line, level, rule, message))
        if args.github:
            print("::%s file=%s,line=%d,title=%s::%s" % (level, path, line, rule, message))

    errors = sum(1 for f in findings if f[2] == "error")
    warnings = len(findings) - errors
    print("\n%d notes checked: %d error(s), %d warning(s)" % (count, errors, warnings))
    return 1 if errors or (args.strict and warnings) else 0


if __name__ == "__main__":
    sys.exit(main())
