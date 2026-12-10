export interface NoteFrontmatter {
  title: string;
  tags: string[];
  created: string;
  updated: string;
  status: 'active' | 'draft' | 'archived' | 'completed' | 'permanent';
  type: 'permanent' | 'fleeting' | 'log' | 'feature' | 'decision' | 'concept';
  project?: string;
  area?: 'work' | 'personal';
}

export interface Note {
  path: string;
  frontmatter: NoteFrontmatter;
  body: string;
}

export interface NoteSummary {
  path: string;
  title: string;
  status: string;
  type: string;
  area?: string;
  project?: string;
  updated: string;
}

export interface LintIssue {
  level: 'error' | 'warning';
  message: string;
  field?: string;
}

export interface LintRules {
  requiredKeys: string[];
  allowedStatus: string[];
  allowedType: string[];
  allowedArea: string[];
  filenameRegex: string;
  filenameExceptions: string[];
  minWikilinks: number;
}

export interface VaultStats {
  totalNotes: number;
  activeProjects: number;
  pendingTasks: number;
  recentNotes: NoteSummary[];
}

export interface SearchResult {
  notes: NoteSummary[];
  totalCount: number;
}

export interface TreeNode {
  name: string;
  path: string;
  type: 'directory' | 'file';
  children?: TreeNode[];
}

export interface BrowseFilters {
  query: string;
  tag: string;
  type: string;
  status: string;
  area: string;
  project: string;
}

export interface ApiResult<T> {
  result: T;
}

export interface HealthStatus {
  status: string;
  version?: string;
}

export interface PlatformConfig {
  vaultPath: string;
  gitRemote?: string;
  [key: string]: unknown;
}