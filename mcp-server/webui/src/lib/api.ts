import type {
  ApiResult,
  BrowseFilters,
  HealthStatus,
  LintRules,
  Note,
  NoteFrontmatter,
  NoteSummary,
  PlatformConfig,
  SearchResult,
  TreeNode,
  VaultStats,
} from './types';

async function get<T>(path: string): Promise<T> {
  const res = await fetch(path);
  if (!res.ok) {
    throw new Error(`GET ${path}: ${res.status} ${res.statusText}`);
  }
  return res.json() as Promise<T>;
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    throw new Error(`POST ${path}: ${res.status} ${res.statusText}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  tools: {
    searchNotes: (params: BrowseFilters) =>
      post<ApiResult<SearchResult>>('/api/tools/search_notes', params),

    readNote: (params: { path: string }) =>
      post<ApiResult<Note>>('/api/tools/read_note', params),

    createNote: (params: { path: string; frontmatter: NoteFrontmatter; body: string }) =>
      post<ApiResult<{ path: string }>>('/api/tools/create_note', params),

    updateNote: (params: { path: string; frontmatter?: NoteFrontmatter; body?: string }) =>
      post<ApiResult<{ path: string }>>('/api/tools/update_note', params),

    lintVault: (params?: { paths?: string[] }) =>
      post<ApiResult<{ issues: Array<{ path: string; level: string; message: string }> }>>(
        '/api/tools/lint_vault',
        params ?? {},
      ),

    listProject: (params: { project: string }) =>
      post<ApiResult<{ notes: NoteSummary[] }>>('/api/tools/list_project', params),

    resolveLink: (params: { link: string; from?: string }) =>
      post<ApiResult<{ path: string | null }>>('/api/tools/resolve_link', params),

    getBacklinks: (params: { path: string }) =>
      post<ApiResult<{ backlinks: string[] }>>('/api/tools/get_backlinks', params),

    searchRecipes: (params: { query: string }) =>
      post<ApiResult<{ recipes: NoteSummary[] }>>('/api/tools/search_recipes', params),

    getSessionState: (params?: { project?: string }) =>
      post<ApiResult<VaultStats>>('/api/tools/get_session_state', params ?? {}),

    listTemplates: () =>
      post<ApiResult<{ templates: string[] }>>('/api/tools/list_templates', {}),

    createNoteFromTemplate: (params: { template: string; path: string; frontmatter: NoteFrontmatter }) =>
      post<ApiResult<{ path: string }>>('/api/tools/create_note_from_template', params),

    graphNeighbors: (params: { path: string; depth?: number }) =>
      post<ApiResult<{ neighbors: Array<{ path: string; label: string }> }>>(
        '/api/tools/graph_neighbors',
        params,
      ),
  },

  system: {
    health: () => get<HealthStatus>('/api/health'),
    lintRules: () => get<LintRules>('/api/lint-rules'),
    triggerSync: () => post<ApiResult<{ status: string }>>('/api/sync', {}),
    config: () => get<PlatformConfig>('/api/config'),
  },
};