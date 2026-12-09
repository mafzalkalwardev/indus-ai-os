import {useEffect, useState} from 'react'
import {api} from './api'

const labels: Record<string, string> = {
  'files.list': 'List workspace files', 'files.read': 'Read workspace text', 'files.write': 'Write workspace text',
  'terminal.sha256': 'Calculate SHA-256', 'terminal.lines': 'Count lines',
  'browser.inspect': 'Read local page', 'browser.follow': 'Follow a local link',
  'browser.click': 'Click a local button',
  'browser.screenshot': 'Capture local page', 'desktop.open_workspace': 'Open workspace in file manager',
  'desktop.screenshot': 'Capture primary display',
  'clipboard.copy_file': 'Copy workspace text to Windows clipboard',
  'desktop.reveal_file': 'Select workspace file in Windows Explorer',
  'document.extract': 'Extract document text', 'diagnostics.resources': 'Read hardware resources',
}

type Status = {actions: string[]; stopped: boolean}
type AuditEvent = {at: string; action: string; result: string}
export type ToolProposal = {
  token: string; expires_in_seconds: number
  preview: {action: string; description: string; path?: string; url?: string; link?: string; content_bytes?: number}
}

export function ToolPreview({proposal}: {proposal: ToolProposal}) {
  const preview = proposal.preview
  return <div>
    <p>{preview.description}</p>
    {preview.path !== undefined && <p>Workspace path <code>{preview.path}</code></p>}
    {preview.url && <p>URL <code>{preview.url}</code></p>}
    {preview.link && <p>{preview.action === 'browser.click' ? 'Button name' : 'Link text'} <code>{preview.link}</code></p>}
    {preview.content_bytes !== undefined && <p>{preview.content_bytes} bytes of UTF-8 text</p>}
    <p>Approval valid for up to {proposal.expires_in_seconds} seconds from when this preview loaded.</p>
  </div>
}

export function ToolResult({result}: {result: Record<string, unknown>}) {
  return typeof result.png === 'string'
    ? <img className="tool-capture" src={'data:image/png;base64,' + result.png}
        alt={result.scope === 'primary-display' ? 'Captured primary display' : 'Captured local page'} />
    : <pre className="tool-output">{String(result.stdout ?? result.text ?? JSON.stringify(result, null, 2))}</pre>
}

export function Tools({project}: {project: string}) {
  const endpoint = '/api/tools/' + encodeURIComponent(project)
  const [status, setStatus] = useState<Status>()
  const [action, setAction] = useState('')
  const [target, setTarget] = useState('')
  const [link, setLink] = useState('')
  const [content, setContent] = useState('')
  const [proposal, setProposal] = useState<ToolProposal>()
  const [result, setResult] = useState<Record<string, unknown>>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [history, setHistory] = useState<AuditEvent[]>()
  const [historyError, setHistoryError] = useState('')
  const browser = action.startsWith('browser.')
  const needsTarget = !['desktop.open_workspace', 'desktop.screenshot', 'diagnostics.resources'].includes(action)

  async function refresh() {
    const current = await api<Status>(endpoint)
    setStatus(current)
    setAction(previous => current.actions.includes(previous) ? previous : current.actions[0] ?? '')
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
          ...(action === 'files.write' && {content}),
        }))
      })
    }}>
      <select aria-label="Operation" value={action} disabled={busy || !!proposal}
        onChange={event => { setAction(event.target.value); setTarget('') }}>
        {status.actions.map(name => <option key={name} value={name}>{labels[name] ?? name}</option>)}
      </select>
      {needsTarget && <input aria-label={browser ? 'Approved loopback URL' : 'Workspace path'}
        placeholder={browser ? 'http://127.0.0.1:8765/' : 'Relative workspace path'}
        required={action !== 'files.list'} disabled={busy || !!proposal} value={target} onChange={event => setTarget(event.target.value)} />}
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
