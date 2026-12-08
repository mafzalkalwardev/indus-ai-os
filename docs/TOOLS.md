# Owner-local tools

Tools are disabled until the owner creates `config/tool-policy.json` in the runtime home. Assign only the actions a project needs. A minimal owner-reviewed example is:

```json
{
  "enabled": true,
  "projects": {
    "local": ["files.list", "files.read", "terminal.sha256", "browser.inspect"]
  },
  "browser_origins": {
    "local": ["http://127.0.0.1:8088"]
  }
}
```

Use the Terminal screen to review and explicitly run one operation. API clients propose a structured operation and execute its one-time token within 60 seconds. The policy is checked at both steps. Emergency stop revokes outstanding tokens, cancels the active asynchronous worker and latches until the runtime restarts. A completed file write or launched desktop action retains its effects.

File tools use project directories under `data_root/workspaces`. Paths are portable relative names. Reads and writes are bounded to 256 KiB. Existing directories are managed by the owner. Symbolic links, junctions, reparse points, hard-linked files and device names are denied. Keep storage private to the owner and avoid concurrent modification by external local processes.

Terminal operations invoke fixed trusted commands with bounded byte input. The browser worker requires Node, the pinned Playwright dependency and Edge or an owner-selected `INDUS_TOOL_BROWSER` executable. It uses a fresh sandboxed browser context with scripts, service workers, downloads, redirects and external navigation disabled. Browser recording is limited to the approved page viewport. Desktop access currently opens the managed workspace in the native file manager, with general desktop interaction and full-display screenshots pending.

The audit records UTC time, project, action and outcome in `data_root/tool-audit.jsonl`. File content, paths, URLs, command output and approval tokens are excluded. The local API has the privileges of the local OS user. Process isolation relies on that user's workspace permissions and the browser sandbox.
