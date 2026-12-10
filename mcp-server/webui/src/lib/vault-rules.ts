import type { LintIssue, LintRules, NoteFrontmatter } from './types';

const DEFAULT_RULES: LintRules = {
  requiredKeys: ['title', 'tags', 'created', 'updated', 'status', 'type'],
  allowedStatus: ['active', 'draft', 'archived', 'completed', 'permanent'],
  allowedType: ['permanent', 'fleeting', 'log', 'feature', 'decision', 'concept'],
  allowedArea: ['work', 'personal'],
  filenameRegex: '^[a-z0-9]+(-[a-z0-9]+)*\\.md$',
  filenameExceptions: ['CLAUDE.md', 'README.md', '_moc.md', 'index.md'],
  minWikilinks: 2,
};

let cachedRules: LintRules = DEFAULT_RULES;

export function setLintRules(rules: LintRules): void {
  cachedRules = rules;
}

export function getLintRules(): LintRules {
  return cachedRules;
}

export function validateFrontmatter(
  fm: Partial<NoteFrontmatter>,
  rules: LintRules = cachedRules,
): LintIssue[] {
  const issues: LintIssue[] = [];

  for (const key of rules.requiredKeys) {
    const value = fm[key as keyof NoteFrontmatter];
    if (value === undefined || value === null || value === '') {
      issues.push({ level: 'error', message: `Missing required field: ${key}`, field: key });
    }
  }

  if (fm.status && !rules.allowedStatus.includes(fm.status)) {
    issues.push({
      level: 'error',
      message: `Invalid status "${fm.status}". Allowed: ${rules.allowedStatus.join(', ')}`,
      field: 'status',
    });
  }

  if (fm.type && !rules.allowedType.includes(fm.type)) {
    issues.push({
      level: 'error',
      message: `Invalid type "${fm.type}". Allowed: ${rules.allowedType.join(', ')}`,
      field: 'type',
    });
  }

  if (fm.area && !rules.allowedArea.includes(fm.area)) {
    issues.push({
      level: 'error',
      message: `Invalid area "${fm.area}". Allowed: ${rules.allowedArea.join(', ')}`,
      field: 'area',
    });
  }

  if (!Array.isArray(fm.tags)) {
    issues.push({ level: 'error', message: 'Tags must be an array', field: 'tags' });
  }

  return issues;
}

export function validateFilename(
  name: string,
  rules: LintRules = cachedRules,
): LintIssue[] {
  const issues: LintIssue[] = [];
  const basename = name.split('/').pop() ?? name;

  if (rules.filenameExceptions.includes(basename)) {
    return issues;
  }

  const regex = new RegExp(rules.filenameRegex);
  if (!regex.test(basename)) {
    issues.push({
      level: 'error',
      message: `Filename "${basename}" must be kebab-case (e.g., my-note.md)`,
      field: 'filename',
    });
  }

  return issues;
}

export function validateBody(
  body: string,
  rules: LintRules = cachedRules,
): LintIssue[] {
  const issues: LintIssue[] = [];

  const wikilinkMatches = body.match(/\[\[[^\]]+\]\]/g);
  const wikilinkCount = wikilinkMatches?.length ?? 0;
  if (wikilinkCount < rules.minWikilinks) {
    issues.push({
      level: 'warning',
      message: `Minimum ${rules.minWikilinks} wikilinks recommended (found ${wikilinkCount})`,
      field: 'body',
    });
  }

  const mdLinkPattern = /\[([^\]]*)\]\((?!https?:\/\/)([^)]+)\)/g;
  let match: RegExpExecArray | null;
  while ((match = mdLinkPattern.exec(body)) !== null) {
    const linkTarget = match[2];
    if (linkTarget.endsWith('.md') || !linkTarget.includes('.')) {
      issues.push({
        level: 'warning',
        message: `Use [[wikilinks]] instead of markdown links for internal notes (found: [${match[1]}](${linkTarget}))`,
        field: 'body',
      });
    }
  }

  return issues;
}