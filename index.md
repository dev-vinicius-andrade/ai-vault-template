---
title: "AI Vault — Index"
tags: [index, moc]
created: 2026-12-09
updated: 2026-12-09
status: active
type: permanent
---

# AI Vault — Index

Entry point for agents and humans. Rules for writing notes are in `CLAUDE.md` at the vault root.
This file only navigates: it links work and personal projects but holds no project content.

## Projects

### Work
None yet. `/save` creates `work/<project>/` on a repo's first save; add its map here:
`- [[work/<project>/_moc|<project>]]: one-line description`

### Personal
None yet. Same format under `personal/<project>/`.

## Session logs without a project folder
None. `/save` gives a repo its project folder on the first save, so `logs/` at the vault root
only receives sessions run outside any repo.

## Open items from recent session logs
Rendered by the Tasks plugin in Obsidian; agents read the `## Pending` section of the logs instead.
Only logs created in the last 14 days: a pending item is a snapshot, nobody ticks it off later.

```tasks
not done
path includes /logs/
filter by function task.file.property('created') >= moment().subtract(14, 'days').format('YYYY-MM-DD')
group by function task.file.folder
group by filename
sort by path reverse
short mode
```

## Recipes
- [[recipes/_moc|Recipes]]: how repeatable tasks are done. Search it before creating, deploying or restarting something.

## Permanent notes
None yet. Group them by topic here as they appear (`### <topic>` then `- [[note]]: one line`).

## Views
Obsidian Bases over note frontmatter, in `bases/`:
- [[notes.base]]: all notes — recent, by project, stale, missing frontmatter, fewer than 2 links
- [[session-logs.base]]: session logs — latest, by project, last 7 days
- [[features.base]]: features and decisions
- [[permanent.base]]: permanent notes

## Folders
`work/`, `personal/`, `permanent/`, `recipes/`, `inbox/`, `fleeting/`, `templates/`, `logs/`, `references/`,
`chats/`, `graphify/`, `bases/`. Purpose of each is in `CLAUDE.md`.

## Imported chats
None yet.
