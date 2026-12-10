import { useEffect, useState } from 'react';
import { api } from '@/lib/api';

interface ToolMeta {
 name: string;
 description: string;
 parameters: Record<string, unknown>;
 required_params: string[];
}

export function McpDocsPage() {
 const [tools, setTools] = useState<ToolMeta[]>([]);
 const [loading, setLoading] = useState(true);
 const [error, setError] = useState<string | null>(null);
 const [expandedTool, setExpandedTool] = useState<string | null>(null);

 useEffect(() => {
 async function loadTools() {
 try {
 setLoading(true);
 // Fetch all tools by calling list_templates (which returns tool metadata)
 // Actually, we need a dedicated endpoint. Let's use the OpenAPI spec instead.
 const response = await fetch('/openapi.json');
 if (!response.ok) throw new Error(`Failed to fetch OpenAPI spec: ${response.status}`);
 const spec = await response.json();

 // Extract tool endpoints from /api/tools/* paths
 const toolEndpoints: ToolMeta[] = [];
 for (const [path, methods] of Object.entries(spec.paths || {})) {
 if (path.startsWith('/api/tools/') && path !== '/api/tools/{tool_name:path}') {
 const postMethod = (methods as Record<string, unknown>).post as Record<string, unknown> | undefined;
 if (postMethod) {
 const toolName = path.replace('/api/tools/', '');
 const requestBody = postMethod.requestBody as Record<string, unknown> | undefined;
 let params: Record<string, unknown> = {};
 let requiredParams: string[] = [];
 if (requestBody) {
 const content = requestBody.content as Record<string, unknown> | undefined;
 const jsonSchema = content?.['application/json'] as Record<string, unknown> | undefined;
 const schema = jsonSchema?.schema as Record<string, unknown> | undefined;
 if (schema) {
 params = (schema.properties as Record<string, unknown>) || {};
 requiredParams = (schema.required as string[]) || [];
 }
 }
 toolEndpoints.push({
 name: toolName,
 description: (postMethod.summary as string) || (postMethod.description as string) || '',
 parameters: params,
 required_params: requiredParams,
 });
 }
 }
 }
 toolEndpoints.sort((a, b) => a.name.localeCompare(b.name));
 setTools(toolEndpoints);
 } catch (err) {
 setError(err instanceof Error ? err.message : 'Unknown error');
 } finally {
 setLoading(false);
 }
 }
 loadTools();
 }, []);

 if (loading) {
 return (
 <div className="space-y-8">
 <h2 className="text-3xl font-bold text-primary">MCP Tools Documentation</h2>
 <p className="text-text-secondary">Loading tool documentation...</p>
 </div>
 );
 }

 if (error) {
 return (
 <div className="space-y-8">
 <h2 className="text-3xl font-bold text-primary">MCP Tools Documentation</h2>
 <div className="rounded-card border border-error/30 bg-error/5 p-6 text-error">{error}</div>
 </div>
 );
 }

 const sseUrl = `${window.location.protocol}//${window.location.hostname}:8765/sse`;

 return (
 <div className="space-y-10">
 <div>
 <h2 className="text-3xl font-bold text-primary">MCP Tools Documentation</h2>
 <p className="mt-2 text-sm text-text-secondary">
 All {tools.length} available MCP tools exposed via the REST API. Each tool accepts a JSON body matching its parameters.
 </p>
 </div>

 {/* Connection Guide */}
 <div className="rounded-card border border-border bg-surface p-6 space-y-6">
 <h3 className="text-xl font-semibold text-primary">How to Connect</h3>
 <p className="text-sm text-text-secondary">
 The AI Vault MCP server supports two transports: <span className="font-mono text-primary">stdio</span> (local process) and <span className="font-mono text-primary">SSE</span> (HTTP). Choose based on your client.
 </p>

 <div className="grid gap-4 md:grid-cols-2">
 {/* Claude Code */}
 <div className="rounded-lg border border-border bg-surface-raised p-5 space-y-3">
 <h4 className="flex items-center gap-2 text-sm font-semibold text-primary">Claude Code</h4>
 <p className="text-xs text-text-secondary">Add to <code className="font-mono text-primary">~/.claude/settings.json</code>:</p>
 <div className="space-y-2">
 <p className="text-xs font-medium uppercase tracking-wider text-text-secondary">Remote (SSE)</p>
 <pre className="overflow-x-auto rounded-lg bg-[#1a1a1a] p-3 font-mono text-xs text-text-secondary">{`{
 "mcpServers": {
 "ai-vault": {
 "url": "${sseUrl}"
 }
 }
}`}</pre>
 <p className="text-xs font-medium uppercase tracking-wider text-text-secondary">Local (stdio)</p>
 <pre className="overflow-x-auto rounded-lg bg-[#1a1a1a] p-3 font-mono text-xs text-text-secondary">{`{
 "mcpServers": {
 "ai-vault": {
 "command": "/path/to/server.py",
 "env": { "VAULT_DIR": "/path/to/vault" }
 }
 }
}`}</pre>
 </div>
 </div>

 {/* Claude Desktop */}
 <div className="rounded-lg border border-border bg-surface-raised p-5 space-y-3">
 <h4 className="flex items-center gap-2 text-sm font-semibold text-primary">Claude Desktop</h4>
 <p className="text-xs text-text-secondary">Edit <code className="font-mono text-primary">claude_desktop_config.json</code>:</p>
 <div className="space-y-2">
 <p className="text-xs font-medium uppercase tracking-wider text-text-secondary">Remote (SSE)</p>
 <pre className="overflow-x-auto rounded-lg bg-[#1a1a1a] p-3 font-mono text-xs text-text-secondary">{`{
 "mcpServers": {
 "ai-vault": {
 "url": "${sseUrl}"
 }
 }
}`}</pre>
 <p className="text-xs font-medium uppercase tracking-wider text-text-secondary">Local (stdio)</p>
 <pre className="overflow-x-auto rounded-lg bg-[#1a1a1a] p-3 font-mono text-xs text-text-secondary">{`{
 "mcpServers": {
 "ai-vault": {
 "command": "/path/to/server.py",
 "env": { "VAULT_DIR": "/path/to/vault" }
 }
 }
}`}</pre>
 </div>
 <p className="text-xs italic text-text-secondary">Restart Claude Desktop after editing.</p>
 </div>

 {/* Cursor */}
 <div className="rounded-lg border border-border bg-surface-raised p-5 space-y-3">
 <h4 className="flex items-center gap-2 text-sm font-semibold text-primary">Cursor</h4>
 <p className="text-xs text-text-secondary">Settings → MCP → Add Server:</p>
 <div className="space-y-2">
 <p className="text-xs font-medium uppercase tracking-wider text-text-secondary">Remote (SSE)</p>
 <div className="rounded-lg bg-[#1a1a1a] p-3 font-mono text-xs text-text-secondary space-y-1">
 <div><span className="text-text-secondary">Name:</span> <span className="text-primary">ai-vault</span></div>
 <div><span className="text-text-secondary">Type:</span> <span className="text-primary">SSE</span></div>
 <div><span className="text-text-secondary">URL:</span> <span className="text-primary">{sseUrl}</span></div>
 </div>
 <p className="text-xs font-medium uppercase tracking-wider text-text-secondary">Local (stdio)</p>
 <div className="rounded-lg bg-[#1a1a1a] p-3 font-mono text-xs text-text-secondary space-y-1">
 <div><span className="text-text-secondary">Name:</span> <span className="text-primary">ai-vault</span></div>
 <div><span className="text-text-secondary">Type:</span> <span className="text-primary">Command</span></div>
 <div><span className="text-text-secondary">Cmd:</span> <span className="text-primary">/path/to/server.py</span></div>
 </div>
 </div>
 </div>

 {/* VS Code */}
 <div className="rounded-lg border border-border bg-surface-raised p-5 space-y-3">
 <h4 className="flex items-center gap-2 text-sm font-semibold text-primary">VS Code</h4>
 <p className="text-xs text-text-secondary">Add to <code className="font-mono text-primary">.vscode/mcp.json</code>:</p>
 <div className="space-y-2">
 <p className="text-xs font-medium uppercase tracking-wider text-text-secondary">Remote (SSE)</p>
 <pre className="overflow-x-auto rounded-lg bg-[#1a1a1a] p-3 font-mono text-xs text-text-secondary">{`{
 "servers": {
 "ai-vault": {
 "type": "sse",
 "url": "${sseUrl}"
 }
 }
}`}</pre>
 <p className="text-xs font-medium uppercase tracking-wider text-text-secondary">Local (stdio)</p>
 <pre className="overflow-x-auto rounded-lg bg-[#1a1a1a] p-3 font-mono text-xs text-text-secondary">{`{
 "servers": {
 "ai-vault": {
 "type": "stdio",
 "command": "/path/to/server.py",
 "env": { "VAULT_DIR": "/path/to/vault" }
 }
 }
}`}</pre>
 </div>
 </div>
 </div>

 {/* SDK Examples */}
 <div className="space-y-3 pt-2">
 <h4 className="text-sm font-semibold text-primary">Programmatic Access</h4>
 <div className="grid gap-4 md:grid-cols-2">
 <div className="space-y-2">
 <p className="text-xs font-medium uppercase tracking-wider text-text-secondary">Python (mcp SDK)</p>
 <pre className="overflow-x-auto rounded-lg bg-[#1a1a1a] p-3 font-mono text-xs text-text-secondary">{`from mcp import ClientSession
from mcp.client.sse import sse_client

async with sse_client("${sseUrl}") as (r, w):
 async with ClientSession(r, w) as s:
 await s.initialize()
 result = await s.call_tool(
 "search_notes", {"query": "dotnet"}
 )`}</pre>
 </div>
 <div className="space-y-2">
 <p className="text-xs font-medium uppercase tracking-wider text-text-secondary">TypeScript (@modelcontextprotocol/sdk)</p>
 <pre className="overflow-x-auto rounded-lg bg-[#1a1a1a] p-3 font-mono text-xs text-text-secondary">{`import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { SSEClientTransport } from "@modelcontextprotocol/sdk/client/sse.js";

const transport = new SSEClientTransport(
 new URL("${sseUrl}")
);
const client = new Client({ name: "my-app", version: "1.0.0" });
await client.connect(transport);
const result = await client.callTool({
 name: "search_notes",
 arguments: { query: "dotnet" }
});`}</pre>
 </div>
 </div>
 </div>
 </div>

 {/* Tool Endpoints */}
 <div className="space-y-3">
 {tools.map((tool) => {
 const isExpanded = expandedTool === tool.name;
 return (
 <div key={tool.name} className="rounded-card border border-border bg-surface overflow-hidden">
 <button
 type="button"
 onClick={() => setExpandedTool(isExpanded ? null : tool.name)}
 className="flex w-full items-center justify-between px-6 py-4 text-left transition-colors hover:bg-surface-raised"
 >
 <div className="flex items-center gap-3">
 <span className="rounded-button bg-secondary/20 px-2 py-0.5 font-mono text-xs font-medium text-secondary">
 POST
 </span>
 <span className="font-mono text-sm text-primary">/api/tools/{tool.name}</span>
 </div>
 <span className="text-text-secondary transition-transform" style={{ transform: isExpanded ? 'rotate(180deg)' : 'none' }}>
 ▾
 </span>
 </button>

 {isExpanded && (
 <div className="border-t border-border px-6 py-5 space-y-4">
 {tool.description && (
 <p className="text-sm text-text-secondary leading-relaxed">{tool.description}</p>
 )}

 {Object.keys(tool.parameters).length > 0 ? (
 <div>
 <h4 className="mb-3 text-xs font-medium uppercase tracking-wider text-text-secondary">Parameters</h4>
 <div className="space-y-2">
 {Object.entries(tool.parameters).map(([paramName, paramSchema]) => {
 const schema = paramSchema as Record<string, unknown>;
 const isRequired = tool.required_params.includes(paramName);
 const paramType = schema.type || schema.anyOf ? 'string | null' : 'unknown';
 const defaultValue = schema.default !== undefined ? String(schema.default) : undefined;
 return (
 <div key={paramName} className="flex items-baseline gap-3 rounded-lg bg-surface-raised px-4 py-2.5">
 <span className="font-mono text-sm text-primary">{paramName}</span>
 <span className="text-xs text-text-secondary">{paramType}</span>
 {isRequired && (
 <span className="rounded bg-error/20 px-1.5 py-0.5 text-[10px] font-medium text-error">required</span>
 )}
 {defaultValue !== undefined && (
 <span className="text-xs text-text-secondary">default: {defaultValue}</span>
 )}
 </div>
 );
 })}
 </div>
 </div>
 ) : (
 <p className="text-sm italic text-text-secondary">No parameters required.</p>
 )}

 <div className="rounded-lg bg-[#1a1a1a] p-4">
 <h4 className="mb-2 text-xs font-medium uppercase tracking-wider text-text-secondary">Example Request</h4>
 <pre className="overflow-x-auto font-mono text-xs text-text-secondary">
{`curl -X POST https://vault.example.com/api/tools/${tool.name} \\
 -H "Content-Type: application/json" \\
 -d '${JSON.stringify(
 Object.fromEntries(
 Object.entries(tool.parameters).map(([k, v]) => {
 const schema = v as Record<string, unknown>;
 const defaultVal = schema.default;
 return [k, defaultVal !== undefined ? defaultVal : schema.type === 'integer' ? 0 : ''];
 }),
 ),
 null,
 2,
 )}'`}
 </pre>
 </div>
 </div>
 )}
 </div>
 );
 })}
 </div>
 </div>
 );
}