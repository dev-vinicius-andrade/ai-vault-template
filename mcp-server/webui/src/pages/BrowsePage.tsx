import { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useBrowseStore } from '@/stores/browse-store';

export function BrowsePage() {
  const { filters, results, loading, error, setFilter, search, loadTree } = useBrowseStore();
  const navigate = useNavigate();

  useEffect(() => {
    loadTree();
    search();
  }, [loadTree, search]);

  const handleSearchChange = (value: string) => {
    setFilter('query', value);
    setTimeout(() => search(), 300);
  };

  return (
    <div className="space-y-8">
      <h2 className="text-3xl font-bold text-primary">Browse Notes</h2>

      <div className="flex flex-col gap-5 rounded-card border border-border bg-surface p-6 md:flex-row md:items-end">
        <div className="flex-1">
          <label htmlFor="search-input" className="mb-2 block text-xs font-medium uppercase tracking-wide text-text-secondary">
            Search
          </label>
          <input
            id="search-input"
            type="text"
            value={filters.query}
            onChange={(e) => handleSearchChange(e.target.value)}
            placeholder="Search notes by title or content..."
            className="w-full rounded-input border border-border bg-[#222930] px-4 py-2.5 text-sm text-text placeholder:text-text-secondary focus:border-secondary focus:outline-none focus:ring-1 focus:ring-secondary"
          />
        </div>
        <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
          <FilterSelect
            label="Status"
            value={filters.status}
            onChange={(v) => { setFilter('status', v); search(); }}
            options={['', 'active', 'draft', 'archived', 'completed', 'permanent']}
          />
          <FilterSelect
            label="Type"
            value={filters.type}
            onChange={(v) => { setFilter('type', v); search(); }}
            options={['', 'permanent', 'fleeting', 'log', 'feature', 'decision', 'concept']}
          />
          <FilterSelect
            label="Area"
            value={filters.area}
            onChange={(v) => { setFilter('area', v); search(); }}
            options={['', 'work', 'personal']}
          />
          <div className="flex items-end">
            <button
              type="button"
              onClick={() => search()}
              className="w-full rounded-button border border-border bg-surface px-4 py-2.5 text-sm font-medium text-primary transition-colors hover:border-secondary"
            >
              Search
            </button>
          </div>
        </div>
      </div>

      {error && (
        <div className="rounded-card border border-error/30 bg-error/5 px-5 py-4 text-sm text-error">
          {error}
        </div>
      )}

      {loading ? (
        <div className="text-text-secondary">Searching...</div>
      ) : results.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-12 text-text-secondary">
          <span className="mb-2 text-2xl opacity-50">#</span>
          <p className="text-sm">No notes match your filters.</p>
        </div>
      ) : (
        <ul className="space-y-3">
          {results.map((note) => (
            <li key={note.path}>
              <button
                type="button"
                onClick={() => navigate(`/editor/${encodeURIComponent(note.path)}`)}
                className="w-full rounded-card border border-border bg-surface p-5 text-left transition-colors hover:border-secondary/50"
              >
                <div className="flex items-center justify-between">
                  <span className="font-medium text-primary">{note.title || note.path}</span>
                  <span className="text-xs text-text-secondary">{note.updated}</span>
                </div>
                <div className="mt-2 flex gap-3 text-xs text-text-secondary">
                  <span className="rounded bg-surface-raised px-2 py-0.5">{note.status}</span>
                  <span className="rounded bg-surface-raised px-2 py-0.5">{note.type}</span>
                  {note.area && <span>{note.area}</span>}
                  {note.project && <span>{note.project}</span>}
                </div>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function FilterSelect({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: string[];
}) {
  return (
    <div>
      <label className="mb-2 block text-xs font-medium uppercase tracking-wide text-text-secondary">{label}</label>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full rounded-input border border-border bg-[#222930] px-3 py-2.5 text-sm text-text focus:border-secondary focus:outline-none"
      >
        {options.map((opt) => (
          <option key={opt} value={opt}>
            {opt || 'All'}
          </option>
        ))}
      </select>
    </div>
  );
}