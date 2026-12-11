import {useEffect, useState} from 'react'
import {api} from './api'

const labels: Record<string, string> = {
  'files.list': 'List workspace files', 'files.read': 'Read workspace text', 'files.write': 'Write workspace text',
  'terminal.sha256': 'Calculate SHA-256', 'terminal.lines': 'Count lines',
  'browser.inspect': 'Read local page', 'browser.follow': 'Follow a local link',
  'browser.click': 'Click a local button',
  'browser.screenshot': 'Capture local page', 'desktop.open_workspace': 'Open workspace in file manager',
  'desktop.launch_application': 'Launch an approved application',
  'desktop.invoke_button': 'Invoke an approved window button',
  'desktop.set_text': 'Enter text in an approved window',
  'desktop.screenshot': 'Capture primary display',
  'desktop.screenshot_display': 'Capture selected display',
  'clipboard.copy_file': 'Copy workspace text to Windows clipboard',
  'desktop.reveal_file': 'Select workspace file in Windows Explorer',
  'document.extract': 'Extract document text', 'diagnostics.resources': 'Read hardware resources',
}

type Status = {actions: string[]; stopped: boolean}
type Display = {display_id: string; primary: boolean; width: number; height: number}
type AuditEvent = {at: string; action: string; result: string}
export type ToolProposal = {
  token: string; expires_in_seconds: number
  preview: {action: string; description: string; path?: string; url?: string; link?: string;
    window_title?: string; control_name?: string; display_id?: string; content_bytes?: number; text?: string;
    application_id?: string; executable?: string}
}

export function ToolPreview({proposal}: {proposal: ToolProposal}) {
  const preview = proposal.preview
  return <div>
    <p>{preview.description}</p>
    {preview.path !== undefined && <p>Workspace path <code>{preview.path}</code></p>}
    {preview.url && <p>URL <code>{preview.url}</code></p>}
    {preview.link && <p>{preview.action === 'browser.click' ? 'Button name' : 'Link text'} <code>{preview.link}</code></p>}
    {preview.window_title && <p>Approved window <code>{preview.window_title}</code></p>}
    {preview.control_name && <p>{preview.action === 'desktop.set_text' ? 'Editable field name' : 'Button name'} <code>{preview.control_name}</code></p>}
    {preview.display_id && <p>Selected display <code>{preview.display_id}</code></p>}
    {preview.application_id && <p>Application ID <code>{preview.application_id}</code></p>}
    {preview.executable && <p>Allowlisted executable <code>{preview.executable}</code></p>}
    {preview.text !== undefined && <><p>Exact text to enter</p><pre className="tool-output">{preview.text}</pre></>}
    {preview.content_bytes !== undefined && <p>{preview.content_bytes} bytes of UTF-8 text</p>}
    <p>Approval valid for up to {proposal.expires_in_seconds} seconds from when this preview loaded.</p>
  </div>
}

export function ToolResult({result}: {result: Record<string, unknown>}) {
  return typeof result.png === 'string'
    ? <img className="tool-capture" src={'data:image/png;base64,' + result.png}
        alt={result.scope === 'primary-display' ? 'Captured primary display' :
          result.scope === 'selected-display' ? 'Captured selected display' : 'Captured local page'} />
    : <pre className="tool-output">{String(result.stdout ?? result.text ?? JSON.stringify(result, null, 2))}</pre>
}

export function Tools({project}: {project: string}) {
  const endpoint = '/api/tools/' + encodeURIComponent(project)
  const [status, setStatus] = useState<Status>()
  const [action, setAction] = useState('')
  const [target, setTarget] = useState('')
  const [link, setLink] = useState('')
  const [windowTitle, setWindowTitle] = useState('')
  const [controlName, setControlName] = useState('')
  const [displayId, setDisplayId] = useState('')
  const [applicationId, setApplicationId] = useState('')
  const [displays, setDisplays] = useState<Display[]>([])
  const [content, setContent] = useState('')
  const [proposal, setProposal] = useState<ToolProposal>()
  const [result, setResult] = useState<Record<string, unknown>>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [history, setHistory] = useState<AuditEvent[]>()
  const [historyError, setHistoryError] = useState('')
  const browser = action.startsWith('browser.')
  const needsWindow = action === 'desktop.invoke_button' || action === 'desktop.set_text'
  const needsText = action === 'desktop.set_text'
  const needsDisplay = action === 'desktop.screenshot_display'
  const needsApplication = action === 'desktop.launch_application'
  const needsTarget = !needsWindow && !needsDisplay && !needsApplication &&
    !['desktop.open_workspace', 'desktop.screenshot', 'diagnostics.resources'].includes(action)

  async function refresh() {
    const current = await api<Status>(endpoint)
    setStatus(current)
    setAction(previous => current.actions.includes(previous) ? previous : current.actions[0] ?? '')
    if (current.actions.includes('desktop.screenshot_display')) {
      try {
        setDisplays((await api<{displays: Display[]}>(endpoint + '/displays')).displays)
      } catch {
        setDisplays([])
      }
    } else setDisplays([])
  }

  async function refreshHistory() {
    try {
      setHistory((await api<{events: AuditEvent[]}>(endpoint + '/history')).events)
      setHistoryError('')
    } catch {
      setHistoryError('Tool history is unavailable.')
    }
  }

  useEffect(() => {
    refresh().catch(error => setError(error.message))
    void refreshHistory()
  }, [])

  async function run(operation: () => Promise<void>) {
    setBusy(true)
    setError('')
    try { await operation() } catch (error) {
      setError(error instanceof Error ? error.message : 'Tool request failed')
    } finally {
      await refreshHistory()
      setBusy(false)
    }
  }

  return <section className="panel composer">
    {error && <p className="error" role="alert">{error}</p>}
    {!status && !error && <p role="status">Reading tool policy…</p>}
    {status && !status.actions.length && <p>{status.stopped ? 'Execution stopped. Restart the runtime to reset the stop.' :
      'No tools are enabled for this project. Configure config/tool-policy.json in the portable home.'}</p>}
    <div className="actions">
      <button onClick={() => run(refresh)} disabled={busy}>Refresh policy</button>
      {status?.actions.length ? <button onClick={async () => {
        try {
          await api('/api/tools/stop/all', 'POST')
          setProposal(undefined)
          await refresh()
        } catch (error) { setError(error instanceof Error ? error.message : 'Stop failed') }
      }}>Emergency stop</button> : null}
    </div>
    {status?.actions.length ? <form className="composer" onSubmit={event => {
      event.preventDefault()
      void run(async () => {
        setResult(undefined)
        setProposal(await api<ToolProposal>(endpoint + '/propose', 'POST', {
          action, ...(browser ? {url: target} : needsTarget ? {path: target} : {}),
          ...((action === 'browser.follow' || action === 'browser.click') && {link}),
          ...(needsWindow && {window_title: windowTitle, control_name: controlName}),
          ...(needsDisplay && {display_id: displayId}),
          ...(needsApplication && {application_id: applicationId}),
          ...(['files.write', 'desktop.set_text'].includes(action) ? {content} : {}),
        }))
      })
    }}>
      <select aria-label="Operation" value={action} disabled={busy || !!proposal}
        onChange={event => { setAction(event.target.value); setTarget(''); setWindowTitle(''); setControlName(''); setDisplayId(''); setApplicationId(''); setContent('') }}>
        {status.actions.map(name => <option key={name} value={name}>{labels[name] ?? name}</option>)}
      </select>
      {needsTarget && <input aria-label={browser ? 'Approved loopback URL' : 'Workspace path'}
        placeholder={browser ? 'http://127.0.0.1:8765/' : 'Relative workspace path'}
        required={action !== 'files.list'} disabled={busy || !!proposal} value={target} onChange={event => setTarget(event.target.value)} />}
      {needsWindow && <>
        <input aria-label="Approved window title" maxLength={200} required disabled={busy || !!proposal}
          value={windowTitle} onChange={event => setWindowTitle(event.target.value)} />
        <input aria-label={needsText ? 'Editable field name' : 'Button name'} maxLength={120} required disabled={busy || !!proposal}
          value={controlName} onChange={event => setControlName(event.target.value)} />
      </>}
      {needsText && <textarea aria-label="Text to enter" rows={4} required maxLength={4096}
        disabled={busy || !!proposal} value={content} onChange={event => setContent(event.target.value)} />}
      {needsDisplay && <>
        <input aria-label="Windows display identifier" list="connected-displays" placeholder={'\\\\.\\DISPLAY1'}
          maxLength={32} required disabled={busy || !!proposal}
          value={displayId} onChange={event => setDisplayId(event.target.value)} />
        <datalist id="connected-displays">{displays.map(display => <option key={display.display_id}
          value={display.display_id}>{display.primary ? 'Primary' : 'Connected'} display · {display.width}×{display.height}</option>)}</datalist>
        {!displays.length && <small>Connected display IDs are unavailable; enter an ID such as \\.\DISPLAY1.</small>}
      </>}
      {needsApplication && <input aria-label="Allowlisted application ID" maxLength={32}
        pattern="[a-z][a-z0-9_-]{0,31}" placeholder="editor" required disabled={busy || !!proposal}
        value={applicationId} onChange={event => setApplicationId(event.target.value)} />}
      {(action === 'browser.follow' || action === 'browser.click') && <input
        aria-label={action === 'browser.click' ? 'Button name' : 'Link text'} required disabled={busy || !!proposal}
        value={link} onChange={event => setLink(event.target.value)} />}
      {action === 'files.write' && <textarea aria-label="File content" rows={6} disabled={busy || !!proposal}
        maxLength={262144} value={content} onChange={event => setContent(event.target.value)} />}
      {proposal ? <>
        <div role="status"><ToolPreview proposal={proposal} /></div>
        <div className="actions">
          <button type="button" className="primary" disabled={busy} onClick={() => run(async () => {
            setProposal(undefined)
            setResult(await api<Record<string, unknown>>(endpoint + '/execute', 'POST', {token: proposal.token}))
          })}>Approve and run</button>
          <button type="button" disabled={busy} onClick={() => run(async () => {
            setProposal(undefined)
            await api(endpoint + '/discard', 'POST', {token: proposal.token})
          })}>Discard proposal</button>
        </div>
      </> : <div className="actions"><button className="primary" disabled={busy}>Review operation</button></div>}
    </form> : null}
    {result && <ToolResult result={result} />}
    <section aria-labelledby="tool-history-heading">
      <h2 id="tool-history-heading">Tool history</h2>
      {historyError ? <p role="alert">{historyError}</p> : !history ? <p role="status">Reading tool history…</p> :
        history.length === 0 ? <p>No tool events for this project.</p> :
          <div className="table-scroll"><table>
            <thead><tr><th>Time</th><th>Operation</th><th>Outcome</th></tr></thead>
            <tbody>{history.map((event, index) => <tr key={event.at + '-' + index}>
              <td><time dateTime={event.at}>{new Date(event.at).toLocaleString()}</time></td>
              <td>{labels[event.action] ?? event.action}</td><td>{event.result}</td>
            </tr>)}</tbody>
          </table></div>}
    </section>
  </section>
}
