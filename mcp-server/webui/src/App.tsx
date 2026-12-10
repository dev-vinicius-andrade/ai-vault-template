import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { Layout } from './components/Layout';
import { DashboardPage } from './pages/DashboardPage';
import { BrowsePage } from './pages/BrowsePage';
import { EditorPage } from './pages/EditorPage';
import { SettingsPage } from './pages/SettingsPage';
import { McpDocsPage } from './pages/McpDocsPage';

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/browse" element={<BrowsePage />} />
          <Route path="/editor/:path" element={<EditorPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/mcp-docs" element={<McpDocsPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}