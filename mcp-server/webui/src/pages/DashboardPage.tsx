import { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useVaultStore } from '@/stores/vault-store';

export function DashboardPage() {
  const { stats, recentNotes, loading, error, fetchDashboard } = useVaultStore();
  const navigate = useNavigate();

  useEffect(() => {
    fetchDashboard();
  }, [fetchDashboard]);

  if (loading && !stats) {
    return <div className="text-text-secondary">Loading dashboard...</div>;
  }

  return (
    <div className="space-y-10">
      <h2 className="text-3xl font-bold text-primary">Dashboard</h2>

      {error && (
        <div className="rounded-card border border-error/30 bg-error/5 px-5 py-4 text-sm text-error">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 md:grid-cols-3">
        <StatCard label="Total Notes" value={stats?.totalNotes ?? 0} />
        <StatCard label="Active Projects" value={stats?.activeProjects ?? 0} />
        <StatCard label="Pending Tasks" value={stats?.pendingTasks ?? 0} />
      </div>

      <section>
        <div className="mb-5 flex items-center justify-between">
          <h3 className="text-xl font-semibold text-primary">Recent Notes</h3>
          <button
            type="button"
            onClick={() => navigate('/browse')}
            className="text-sm font-medium text-secondary hover:text-primary"
          >
            View all
          </button>
        </div>
        {recentNotes.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-12 text-text-secondary">
            <span className="mb-2 text-2xl opacity-50">~</span>
            <p className="text-sm">No recent notes found.</p>
          </div>
        ) : (
          <ul className="space-y-3">
            {recentNotes.map((note) => (
              <li key={note.path}>
                <button
                  type="button"
                  onClick={() => navigate(`/editor/${encodeURIComponent(note.path)}`)}
                  className="w-full rounded-card border border-border bg-surface p-6 text-left transition-colors hover:border-secondary/50"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-primary">{note.title || note.path}</span>
                    <span className="text-xs text-text-secondary">{note.updated}</span>
                  </div>
                  <div className="mt-2 flex gap-3 text-xs text-text-secondary">
                    <span>{note.status}</span>
                    <span>{note.type}</span>
                    {note.project && <span>{note.project}</span>}
                  </div>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function StatCard({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-card border border-border bg-surface p-6">
      <p className="text-xs font-medium uppercase tracking-wide text-text-secondary">{label}</p>
      <p className="mt-2 text-4xl font-bold text-primary">{value}</p>
    </div>
  );
}