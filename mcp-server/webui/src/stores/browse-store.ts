import { create } from 'zustand';
import { api } from '@/lib/api';
import type { BrowseFilters, NoteSummary, TreeNode } from '@/lib/types';

interface BrowseState {
  filters: BrowseFilters;
  results: NoteSummary[];
  treeData: TreeNode[];
  loading: boolean;
  error: string | null;
  setFilter: (key: keyof BrowseFilters, value: string) => void;
  search: () => Promise<void>;
  loadTree: () => Promise<void>;
}

const defaultFilters: BrowseFilters = {
  query: '',
  tag: '',
  type: '',
  status: '',
  area: '',
  project: '',
};

export const useBrowseStore = create<BrowseState>((set, get) => ({
  filters: { ...defaultFilters },
  results: [],
  treeData: [],
  loading: false,
  error: null,

  setFilter: (key, value) => {
    set((state) => ({ filters: { ...state.filters, [key]: value } }));
  },

  search: async () => {
    set({ loading: true, error: null });
    try {
      const raw = get().filters;
      // Strip empty strings and map frontend field names to MCP tool parameter names
      // Frontend uses "type" but MCP tool expects "note_type"
      const params: Record<string, string> = {};
      for (const [k, v] of Object.entries(raw)) {
        if (v && v.trim() !== '') {
          const mcpKey = k === 'type' ? 'note_type' : k;
          params[mcpKey] = v;
        }
      }
      const response = await api.tools.searchNotes(params as unknown as BrowseFilters);
      // MCP tool returns an array directly, wrapped by the route as {result: [...]}
      const notes = Array.isArray(response.result) ? response.result : (response.result as any)?.notes ?? [];
      set({ results: notes, loading: false });
    } catch (err) {
      set({
        loading: false,
        error: err instanceof Error ? err.message : 'Search failed',
        results: [],
      });
    }
  },

  loadTree: async () => {
    try {
      const workResponse = await api.tools.listProject({ project: '' });
      const notes = workResponse.result.notes ?? [];
      const tree = buildTreeFromNotes(notes);
      set({ treeData: tree });
    } catch {
      set({ treeData: [] });
    }
  },
}));

function buildTreeFromNotes(notes: NoteSummary[]): TreeNode[] {
  const root: TreeNode[] = [];
  for (const note of notes) {
    const parts = note.path.split('/');
    let currentLevel = root;
    for (let i = 0; i < parts.length; i++) {
      const part = parts[i];
      const isFile = i === parts.length - 1;
      const existing = currentLevel.find((n) => n.name === part);
      if (existing) {
        if (!isFile && existing.children) {
          currentLevel = existing.children;
        }
      } else {
        const node: TreeNode = {
          name: part,
          path: parts.slice(0, i + 1).join('/'),
          type: isFile ? 'file' : 'directory',
          children: isFile ? undefined : [],
        };
        currentLevel.push(node);
        if (!isFile && node.children) {
          currentLevel = node.children;
        }
      }
    }
  }
  return root;
}