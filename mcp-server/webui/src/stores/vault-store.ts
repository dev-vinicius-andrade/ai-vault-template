import { create } from 'zustand';
import { api } from '@/lib/api';
import type { NoteSummary, VaultStats } from '@/lib/types';

interface VaultState {
  stats: VaultStats | null;
  recentNotes: NoteSummary[];
  loading: boolean;
  error: string | null;
  fetchDashboard: () => Promise<void>;
  refreshStats: () => Promise<void>;
}

export const useVaultStore = create<VaultState>((set) => ({
  stats: null,
  recentNotes: [],
  loading: false,
  error: null,

  fetchDashboard: async () => {
    set({ loading: true, error: null });
    try {
      const response = await api.tools.getSessionState();
      const stats = response.result;
      set({
        stats,
        recentNotes: stats.recentNotes ?? [],
        loading: false,
      });
    } catch (err) {
      set({
        loading: false,
        error: err instanceof Error ? err.message : 'Failed to load dashboard',
        stats: { totalNotes: 0, activeProjects: 0, pendingTasks: 0, recentNotes: [] },
        recentNotes: [],
      });
    }
  },

  refreshStats: async () => {
    try {
      const response = await api.tools.getSessionState();
      set({ stats: response.result });
    } catch {
      // silent refresh failure
    }
  },
}));