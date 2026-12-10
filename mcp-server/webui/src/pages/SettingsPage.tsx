import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { PlatformConfig } from '@/lib/types';

export function SettingsPage() {
  const [config, setConfig] = useState<PlatformConfig | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.system
      .config()
      .then((data) => {
        setConfig(data);
        setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : 'Failed to load config');
        setLoading(false);
      });
  }, []);

  if (loading) {
    return <div className="text-text-secondary">Loading settings...</div>;
  }

  return (
    <div className="space-y-10">
      <h2 className="text-3xl font-bold text-primary">Platform Settings</h2>

      {error && (
        <div className="rounded-card border border-error/30 bg-error/5 px-5 py-4 text-sm text-error">
          {error}
        </div>
      )}

      {!config && !error && (
        <p className="text-sm text-text-secondary">No configuration available.</p>
      )}

      {config && (
        <div className="rounded-card border border-border bg-surface p-6">
          <h3 className="mb-4 text-sm font-semibold text-primary">Configuration</h3>
          <dl className="space-y-3 text-sm">
            {Object.entries(config).map(([key, value]) => (
              <div key={key} className="flex gap-3">
                <dt className="font-medium text-text-secondary">{key}:</dt>
                <dd className="font-mono text-primary">{String(value)}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}

      <div className="rounded-card border border-border bg-surface p-6">
        <h3 className="mb-4 text-sm font-semibold text-primary">Actions</h3>
        <button
          type="button"
          onClick={() => {
            api.system.triggerSync().catch(() => {});
          }}
          className="rounded-button border border-border bg-surface px-5 py-2.5 text-sm font-medium text-primary transition-colors hover:border-secondary"
        >
          Trigger Sync
        </button>
      </div>
    </div>
  );
}