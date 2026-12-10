import { useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import MDEditor from '@uiw/react-md-editor';
import { useEditorStore } from '@/stores/editor-store';
import type { NoteFrontmatter } from '@/lib/types';

export function EditorPage() {
  const { path } = useParams<{ path: string }>();
  const navigate = useNavigate();
  const {
    note,
    isNew,
    newPath,
    lintResults,
    isDirty,
    isSaving,
    loading,
    error,
    loadNote,
    initNew,
    updateFrontmatter,
    updateBody,
    setNewPath,
    save,
  } = useEditorStore();

  useEffect(() => {
    if (path === 'new') {
      initNew();
    } else if (path) {
      loadNote(decodeURIComponent(path));
    }
  }, [path, initNew, loadNote]);

  const handleSave = async () => {
    const success = await save();
    if (success && isNew) {
      navigate(`/editor/${encodeURIComponent(newPath)}`, { replace: true });
    }
  };

  const hasErrors = lintResults.some((i) => i.level === 'error');
  const warnings = lintResults.filter((i) => i.level === 'warning');
  const errors = lintResults.filter((i) => i.level === 'error');

  if (loading) {
    return <div className="text-text-secondary">Loading note...</div>;
  }

  if (!note) {
    return <div className="text-text-secondary">No note selected.</div>;
  }

  return (
    <div className="space-y-8">
      <div className="flex items-center justify-between">
        <h2 className="text-3xl font-bold text-primary">
          {isNew ? 'New Note' : 'Edit Note'}
        </h2>
        <button
          type="button"
          onClick={handleSave}
          disabled={!isDirty || hasErrors || isSaving}
          className={`rounded-button px-5 py-2.5 text-sm font-medium transition-colors ${
            !isDirty || hasErrors || isSaving
              ? 'cursor-not-allowed bg-surface-raised text-text-secondary'
              : 'bg-primary text-on-primary hover:bg-[#e0e0e0]'
          }`}
        >
          {isSaving ? 'Saving...' : 'Save'}
        </button>
      </div>

      {error && (
        <div className="rounded-card border border-error/30 bg-error/5 px-5 py-4 text-sm text-error">
          {error}
        </div>
      )}

      {isNew && (
        <div>
          <label htmlFor="note-path" className="mb-2 block text-xs font-medium uppercase tracking-wide text-text-secondary">
            File Path
          </label>
          <input
            id="note-path"
            type="text"
            value={newPath}
            onChange={(e) => setNewPath(e.target.value)}
            placeholder="personal/my-note.md"
            className="w-full rounded-input border border-border bg-[#222930] px-4 py-2.5 text-sm text-text placeholder:text-text-secondary focus:border-secondary focus:outline-none focus:ring-1 focus:ring-secondary"
          />
        </div>
      )}

      <FrontmatterForm frontmatter={note.frontmatter} onChange={updateFrontmatter} />

      <div>
        <label className="mb-2 block text-xs font-medium uppercase tracking-wide text-text-secondary">Content</label>
        <div data-color-mode="dark">
          <MDEditor
            value={note.body}
            onChange={(val) => updateBody(val ?? '')}
            height={400}
            preview="live"
          />
        </div>
      </div>

      <LintPanel errors={errors} warnings={warnings} />
    </div>
  );
}

function FrontmatterForm({
  frontmatter,
  onChange,
}: {
  frontmatter: NoteFrontmatter;
  onChange: (fm: Partial<NoteFrontmatter>) => void;
}) {
  return (
    <div className="rounded-card border border-border bg-surface p-6">
      <h3 className="mb-4 text-sm font-semibold text-primary">Frontmatter</h3>
      <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
        <div>
          <label htmlFor="fm-title" className="mb-2 block text-xs font-medium uppercase tracking-wide text-text-secondary">
            Title
          </label>
          <input
            id="fm-title"
            type="text"
            value={frontmatter.title}
            onChange={(e) => onChange({ title: e.target.value })}
            className="w-full rounded-input border border-border bg-[#222930] px-3 py-2.5 text-sm text-text focus:border-secondary focus:outline-none"
          />
        </div>
        <div>
          <label htmlFor="fm-tags" className="mb-2 block text-xs font-medium uppercase tracking-wide text-text-secondary">
            Tags (comma-separated)
          </label>
          <input
            id="fm-tags"
            type="text"
            value={frontmatter.tags.join(', ')}
            onChange={(e) =>
              onChange({ tags: e.target.value.split(',').map((t) => t.trim()).filter(Boolean) })
            }
            className="w-full rounded-input border border-border bg-[#222930] px-3 py-2.5 text-sm text-text focus:border-secondary focus:outline-none"
          />
        </div>
        <div>
          <label htmlFor="fm-status" className="mb-2 block text-xs font-medium uppercase tracking-wide text-text-secondary">
            Status
          </label>
          <select
            id="fm-status"
            value={frontmatter.status}
            onChange={(e) =>
              onChange({ status: e.target.value as NoteFrontmatter['status'] })
            }
            className="w-full rounded-input border border-border bg-[#222930] px-3 py-2.5 text-sm text-text focus:border-secondary focus:outline-none"
          >
            {['active', 'draft', 'archived', 'completed', 'permanent'].map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="fm-type" className="mb-2 block text-xs font-medium uppercase tracking-wide text-text-secondary">
            Type
          </label>
          <select
            id="fm-type"
            value={frontmatter.type}
            onChange={(e) =>
              onChange({ type: e.target.value as NoteFrontmatter['type'] })
            }
            className="w-full rounded-input border border-border bg-[#222930] px-3 py-2.5 text-sm text-text focus:border-secondary focus:outline-none"
          >
            {['permanent', 'fleeting', 'log', 'feature', 'decision', 'concept'].map((t) => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="fm-area" className="mb-2 block text-xs font-medium uppercase tracking-wide text-text-secondary">
            Area
          </label>
          <select
            id="fm-area"
            value={frontmatter.area ?? ''}
            onChange={(e) =>
              onChange({ area: (e.target.value || undefined) as NoteFrontmatter['area'] })
            }
            className="w-full rounded-input border border-border bg-[#222930] px-3 py-2.5 text-sm text-text focus:border-secondary focus:outline-none"
          >
            <option value="">None</option>
            <option value="work">Work</option>
            <option value="personal">Personal</option>
          </select>
        </div>
        <div>
          <label htmlFor="fm-project" className="mb-2 block text-xs font-medium uppercase tracking-wide text-text-secondary">
            Project
          </label>
          <input
            id="fm-project"
            type="text"
            value={frontmatter.project ?? ''}
            onChange={(e) => onChange({ project: e.target.value || undefined })}
            className="w-full rounded-input border border-border bg-[#222930] px-3 py-2.5 text-sm text-text focus:border-secondary focus:outline-none"
          />
        </div>
        <div>
          <label htmlFor="fm-created" className="mb-2 block text-xs font-medium uppercase tracking-wide text-text-secondary">
            Created
          </label>
          <input
            id="fm-created"
            type="date"
            value={frontmatter.created}
            onChange={(e) => onChange({ created: e.target.value })}
            className="w-full rounded-input border border-border bg-[#222930] px-3 py-2.5 text-sm text-text focus:border-secondary focus:outline-none"
          />
        </div>
        <div>
          <label htmlFor="fm-updated" className="mb-2 block text-xs font-medium uppercase tracking-wide text-text-secondary">
            Updated
          </label>
          <input
            id="fm-updated"
            type="date"
            value={frontmatter.updated}
            readOnly
            className="w-full rounded-input border border-border bg-bg px-3 py-2.5 text-sm text-text-secondary"
          />
        </div>
      </div>
    </div>
  );
}

function LintPanel({
  errors,
  warnings,
}: {
  errors: Array<{ message: string; field?: string }>;
  warnings: Array<{ message: string; field?: string }>;
}) {
  if (errors.length === 0 && warnings.length === 0) {
    return (
      <div className="rounded-card border border-success/30 bg-success/5 px-5 py-4 text-sm text-success">
        All validations passed.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {errors.map((err, idx) => (
        <div
          key={`error-${idx}`}
          className="rounded-card border border-error/30 bg-error/5 px-5 py-3 text-sm text-error"
        >
          {err.field && <span className="font-medium">{err.field}: </span>}
          {err.message}
        </div>
      ))}
      {warnings.map((warn, idx) => (
        <div
          key={`warn-${idx}`}
          className="rounded-card border border-warning/30 bg-warning/5 px-5 py-3 text-sm text-warning"
        >
          {warn.field && <span className="font-medium">{warn.field}: </span>}
          {warn.message}
        </div>
      ))}
    </div>
  );
}