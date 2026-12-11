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

To enable application launch, add only owner-reviewed absolute executable paths under a project ID. For example, extend the configuration with an `applications` mapping from application ID to executable path:

```json
"applications": {
  "local": {
    "editor": "C:\\Program Files\\Example Editor\\editor.exe"
  }
}
```

Grant `desktop.launch_application` only to the intended project. The action requires an authenticated owner session, displays the exact executable in its one-use approval preview, rechecks the allowlist and executable path when run, and starts it without a shell or caller-supplied arguments. Links/reparse points and non-executable or non-regular files are denied. The allowlist names a binary but does not sandbox it; only list applications the owner trusts, and do not use it to trigger actions against external accounts.

Use the Terminal screen to review and explicitly run one operation. API clients propose a structured operation and execute its one-time token within 60 seconds. The policy is checked at both steps. Emergency stop revokes outstanding tokens, cancels the active asynchronous worker and latches until the runtime restarts. A completed file write or launched desktop action retains its effects.

The proposal response includes a server-generated preview with the operation and its applicable workspace path, byte count, loopback URL and target name, or allowlisted executable. Each registered capability has its own input rules. The preview does not perform the operation. When owner authentication is configured, the approval belongs to the session that proposed it. Discarding a pending proposal revokes it at the broker.

File tools use project directories under `data_root/workspaces`. Paths are portable relative names. Reads and writes are bounded to 256 KiB. Existing directories are managed by the owner. Symbolic links, junctions, reparse points, hard-linked files and device names are denied. Keep storage private to the owner and avoid concurrent modification by external local processes.

Terminal operations invoke fixed trusted commands with bounded byte input. The browser worker requires Node and Edge or an owner-selected `INDUS_TOOL_BROWSER` executable. The portable archive carries the pinned Playwright dependency. A source checkout uses its existing frontend installation. The worker uses a fresh sandboxed context; service workers, downloads, redirects and external navigation are disabled, and only same-origin GET requests are allowed. Scripts stay disabled for inspection, link following and screenshots. The separately granted `browser.click` action enables scripts only in its disposable context, requires exactly one button with the reviewed accessible name, and returns the updated local page. A click can change the approved local page; non-GET requests remain blocked. Browser recording is limited to the approved page viewport.

On Windows, `desktop.invoke_button` requires owner sign-in, a project grant, and the exact window title in that project's `desktop_windows` policy list. Its preview shows the window title and exact control name. It requires one visible, enabled, uniquely named button and uses UI Automation Invoke or the bounded Windows button message for standard button controls; windows must be visible and not minimized. The target app may change when a button is invoked, so each click requires one-use approval. This control does not type text, use screen coordinates, or launch arbitrary commands. Do not authorize external-account actions without separate owner authorization. Desktop access can also open the project workspace, select a file in Explorer, or capture the primary display as a PNG after owner sign-in, project grant and one-use approval. `desktop.screenshot_display` accepts a Windows display ID such as `\\.\DISPLAY1`, shows the exact target in its approval preview, and checks that the display is attached at execution. The signed-in `GET /api/tools/{project}/displays` endpoint suggests connected display IDs only when that project has the capture grant; discovery is read-only and bounded to sixteen screens and six seconds. Capture runs in a hidden helper with a six-second deadline; images above 4 MiB or outside the supported dimensions are rejected. Pixels and display IDs are returned only to the local dashboard and are not written to tool history. General desktop text entry, physical secondary-display testing and broader platform capture remain pending.

`document.extract` reads a scoped workspace file through the existing bounded UTF-8, Markdown or DOCX extractor. `diagnostics.resources` runs the existing hardware probe in a disposable process with a three-second deadline. Both capabilities require an explicit project grant and a one-time approval.

`clipboard.copy_file` is available on Windows with owner sign-in and an explicit project grant. Its preview names the workspace file and states that it will replace the clipboard. It copies up to 32 KiB of nonempty UTF-8 text and requests exclusion from Windows clipboard history and cloud sync. Other applications in the same desktop session can still access the clipboard. INDUS returns only the byte count and records the operation without logging the text. [Windows clipboard formats](https://learn.microsoft.com/en-us/windows/win32/dataxchg/clipboard-formats)

`desktop.reveal_file` uses the same approval model to select a regular file in Windows Explorer. The action takes a relative workspace path. The separate `desktop.launch_application` action accepts only an ID in the project's `applications` map and launches only that mapped executable; caller-supplied commands and arguments are outside its schema. [Windows Explorer selection API](https://learn.microsoft.com/en-us/windows/win32/api/shlobj_core/nf-shlobj_core-shopenfolderandselectitems)

The audit records UTC time, project, action and outcome in `data_root/tool-audit.jsonl`. The Terminal screen shows recent records for the current project. `GET /api/tools/{project}/history` returns newest-first events, scanning at most the latest 256 KiB of the file and accepting a limit between 1 and 50. File content, paths, URLs, command output and approval tokens are excluded. The local API has the privileges of the local OS user. Process isolation relies on that user's workspace permissions and the browser sandbox.
