// Vault Bootstrap: on every vault open, downloads the plugins listed in plugins.json whose files are missing on this
// machine (they are gitignored), from their GitHub release, then turns on the ones community-plugins.json enables.
// Entry: { id, repo: "owner/name", version: "<release tag>" (omit for latest), desktopOnly?: true }.
// Bump "version" in plugins.json to upgrade on every machine: a manifest with another version is re-downloaded.
const { Plugin, Notice, Platform, requestUrl } = require("obsidian");

const FILES = ["main.js", "manifest.json", "styles.css"]; // styles.css is optional

module.exports = class VaultBootstrap extends Plugin {
  onload() {
    this.app.workspace.onLayoutReady(() =>
      this.ensurePlugins().catch((e) => {
        console.error("[vault-bootstrap]", e);
        new Notice(`Vault Bootstrap: ${e.message}`, 10000);
      }));
  }

  async ensurePlugins() {
    const adapter = this.app.vault.adapter;
    const list = JSON.parse(await adapter.read(`${this.manifest.dir}/plugins.json`));
    const installed = [];
    const failed = [];

    for (const p of list) {
      if (p.desktopOnly && Platform.isMobile) continue;
      const dir = `${this.app.vault.configDir}/plugins/${p.id}`;
      if (await this.isCurrent(dir, p)) continue;
      try {
        await this.download(dir, p);
        installed.push(p.id);
      } catch (e) {
        failed.push(`${p.id} (${e.message})`);
      }
    }

    if (installed.length) {
      const plugins = this.app.plugins;
      await plugins.loadManifests();
      for (const id of installed) {
        // enabledPlugins mirrors community-plugins.json, including plugins that failed to load for being missing
        if (plugins.enabledPlugins.has(id)) {
          await plugins.disablePlugin(id); // reload an upgraded copy
          await plugins.enablePlugin(id);
        }
      }
      new Notice(`Vault Bootstrap installed: ${installed.join(", ")}`);
    }
    if (failed.length) throw new Error(`could not install ${failed.join("; ")}`);
  }

  async isCurrent(dir, p) {
    const adapter = this.app.vault.adapter;
    if (!(await adapter.exists(`${dir}/main.js`)) || !(await adapter.exists(`${dir}/manifest.json`))) return false;
    if (!p.version) return true;
    try {
      return JSON.parse(await adapter.read(`${dir}/manifest.json`)).version === p.version;
    } catch {
      return false;
    }
  }

  async download(dir, p) {
    const adapter = this.app.vault.adapter;
    const base = p.version
      ? `https://github.com/${p.repo}/releases/download/${p.version}`
      : `https://github.com/${p.repo}/releases/latest/download`;
    // fetch everything first, so a failed download never leaves a half-written plugin behind
    const files = {};
    for (const f of FILES) {
      try {
        const res = await requestUrl({ url: `${base}/${f}` });
        files[f] = res.arrayBuffer;
      } catch (e) {
        if (f !== "styles.css") throw new Error(`${f}: ${e.message || e}`);
      }
    }
    if (!(await adapter.exists(dir))) await adapter.mkdir(dir);
    // manifest last: isCurrent() treats a plugin without it as missing
    for (const f of ["main.js", "styles.css", "manifest.json"]) {
      if (files[f]) await adapter.writeBinary(`${dir}/${f}`, files[f]);
    }
  }
};
