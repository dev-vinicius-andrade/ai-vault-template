import { NavLink } from 'react-router-dom';
import { Icon } from '@iconify/react';

const navItems = [
  { to: '/', label: 'Dashboard', icon: 'mdi:view-dashboard-outline' },
  { to: '/browse', label: 'Browse Notes', icon: 'mdi:folder-open-outline' },
  { to: '/editor/new', label: 'New Note', icon: 'mdi:pencil-plus-outline' },
  { to: '/settings', label: 'Settings', icon: 'mdi:cog-outline' },
];

const resourceLinks = [
  { href: '/docs', label: 'API Docs', icon: 'mdi:book-open-page-variant-outline', external: true },
  { href: '/mcp-docs', label: 'MCP Tools', icon: 'mdi:api', external: false },
];

export function Sidebar() {
  return (
    <aside className="flex h-full w-64 flex-shrink-0 flex-col border-r border-border bg-[#1a1a1a]">
      <div className="px-6 py-8">
        <h1 className="text-xl font-bold text-primary">AI Vault</h1>
        <p className="mt-2 text-xs text-text-secondary">Knowledge Platform</p>
      </div>

      <nav className="space-y-1 px-3">
        {navItems.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to === '/'}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-lg px-4 py-3 text-sm transition-colors ${
                isActive
                  ? 'bg-surface-raised font-medium text-primary'
                  : 'text-text-secondary hover:bg-surface hover:text-primary'
              }`
            }
          >
            <Icon icon={item.icon} width={18} height={18} className="flex-shrink-0" />
            {item.label}
          </NavLink>
        ))}
      </nav>

      <div className="mt-auto border-t border-border px-3 py-4">
        <p className="mb-2 px-4 text-xs font-medium uppercase tracking-wider text-text-secondary">
          Resources
        </p>
        {resourceLinks.map((link) =>
          link.external ? (
            <a
              key={link.href}
              href={link.href}
              target="_blank"
              rel="noopener noreferrer"
              onClick={(e) => { e.preventDefault(); window.open(link.href, '_blank', 'noopener,noreferrer'); }}
              className="flex items-center gap-3 rounded-lg px-4 py-3 text-sm text-text-secondary transition-colors hover:bg-surface hover:text-primary"
            >
              <Icon icon={link.icon} width={18} height={18} className="flex-shrink-0" />
              {link.label}
            </a>
          ) : (
            <NavLink
              key={link.href}
              to={link.href}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-4 py-3 text-sm transition-colors ${
                  isActive
                    ? 'bg-surface-raised font-medium text-primary'
                    : 'text-text-secondary hover:bg-surface hover:text-primary'
                }`
              }
            >
              <Icon icon={link.icon} width={18} height={18} className="flex-shrink-0" />
              {link.label}
            </NavLink>
          ),
        )}
      </div>
    </aside>
  );
}