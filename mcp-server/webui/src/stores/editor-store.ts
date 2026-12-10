import { create } from 'zustand';
import { api } from '@/lib/api';
import { validateFrontmatter, validateBody, validateFilename } from '@/lib/vault-rules';
import type { LintIssue, Note, NoteFrontmatter } from '@/lib/types';

interface EditorState {
  note: Note | null;
  isNew: boolean;
  newPath: string;
  lintResults: LintIssue[];
  isDirty: boolean;
  isSaving: boolean;
  loading: boolean;
  error: string | null;
  loadNote: (path: string) => Promise<void>;
  initNew: () => void;
  updateFrontmatter: (fm: Partial<NoteFrontmatter>) => void;
  updateBody: (body: string) => void;
  setNewPath: (path: string) => void;
  validate: () => void;
  save: () => Promise<boolean>;
}

const defaultFrontmatter: NoteFrontmatter = {
  title: '',
  tags: [],
  created: new Date().toISOString().split('T')[0],
  updated: new Date().toISOString().split('T')[0],
  status: 'draft',
  type: 'permanent',
  area: 'personal',
  project: '',
};

export const useEditorStore = create<EditorState>((set, get) => ({
  note: null,
  isNew: false,
  newPath: '',
  lintResults: [],
  isDirty: false,
  isSaving: false,
  loading: false,
  error: null,

  loadNote: async (path) => {
    set({ loading: true, error: null });
    try {
      const response = await api.tools.readNote({ path });
      set({
        note: response.result,
        isNew: false,
        isDirty: false,
        loading: false,
        lintResults: [],
      });
      get().validate();
    } catch (err) {
      set({
        loading: false,
        error: err instanceof Error ? err.message : 'Failed to load note',
      });
    }
  },

  initNew: () => {
    set({
      note: { path: '', frontmatter: { ...defaultFrontmatter }, body: '' },
      isNew: true,
      newPath: '',
      isDirty: false,
      loading: false,
      error: null,
      lintResults: [],
    });
  },

  updateFrontmatter: (fm) => {
    const current = get().note;
    if (!current) return;
    set({
      note: {
        ...current,
        frontmatter: { ...current.frontmatter, ...fm, updated: new Date().toISOString().split('T')[0] },
      },
      isDirty: true,
    });
    get().validate();
  },

  updateBody: (body) => {
    const current = get().note;
    if (!current) return;
    set({ note: { ...current, body }, isDirty: true });
    get().validate();
  },

  setNewPath: (path) => {
    set({ newPath: path, isDirty: true });
    get().validate();
  },

  validate: () => {
    const { note, isNew, newPath } = get();
    if (!note) return;
    const issues: LintIssue[] = [];
    issues.push(...validateFrontmatter(note.frontmatter));
    issues.push(...validateBody(note.body));
    if (isNew) {
      issues.push(...validateFilename(newPath || 'untitled.md'));
    } else {
      issues.push(...validateFilename(note.path));
    }
    set({ lintResults: issues });
  },

  save: async () => {
    const { note, isNew, newPath, lintResults } = get();
    if (!note) return false;
    const hasErrors = lintResults.some((i) => i.level === 'error');
    if (hasErrors) return false;

    set({ isSaving: true, error: null });
    try {
      if (isNew) {
        await api.tools.createNote({
          path: newPath,
          frontmatter: note.frontmatter,
          body: note.body,
        });
      } else {
        await api.tools.updateNote({
          path: note.path,
          frontmatter: note.frontmatter,
          body: note.body,
        });
      }
      set({ isSaving: false, isDirty: false });
      return true;
    } catch (err) {
      set({
        isSaving: false,
        error: err instanceof Error ? err.message : 'Save failed',
      });
      return false;
    }
  },
}));