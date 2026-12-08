import {useEffect, useState} from 'react'
import {api} from './api'

type Plugin = {name: string; version: string; channel: string; capability: string}
type Release = {version: string; channel: string}
type Registry = {plugins: Record<string, Plugin>; releases: Record<string, Release>;
  active: string | null; previous: string | null}

export function Maintenance({plugins}: {plugins: boolean}) {
  const [registry, setRegistry] = useState<Registry>()
  const [selected, setSelected] = useState('')
  const [input, setInput] = useState('')
  const [output, setOutput] = useState<string>()
  const [error, setError] = useState('')
  const [working, setWorking] = useState(false)

  function report(error: unknown) {
    setError(error instanceof Error ? error.message : 'Maintenance data is unavailable')
  }
  useEffect(() => {
    api<Registry>('/api/maintenance').then(data => {
      setRegistry(data)
      setSelected(Object.keys(data.plugins)[0] ?? '')
    }).catch(report)
  }, [])
  if (error && !registry) return <p role="alert" className="error">{error}</p>
  if (!registry) return <p role="status">Reading maintenance status…</p>

  return <div className="voice-layout">
    {error && <p role="alert" className="error">{error}</p>}
    {plugins ? <section className="panel">
      <h2>Active extensions</h2>
      {Object.entries(registry.plugins).length ? <>
        <ul className="workspace-list">{Object.entries(registry.plugins).map(([id, plugin]) =>
          <li key={id}><strong>{plugin.name}</strong><span>{plugin.version} · {plugin.channel} · {plugin.capability}</span></li>)}</ul>
        <form className="composer" onSubmit={async event => {
          event.preventDefault()
          setWorking(true)
          setError('')
          try {
            const result = await api<{text: string}>('/api/maintenance/plugins/' + selected + '/run', 'POST', {text: input})
            setOutput(result.text)
          } catch (error) { report(error) }
          finally { setWorking(false) }
        }}>
          <select aria-label="Plugin" value={selected} onChange={event => setSelected(event.target.value)}>
            {Object.entries(registry.plugins).map(([id, plugin]) => <option key={id} value={id}>{plugin.name}</option>)}
          </select>
          <textarea aria-label="Plugin input" maxLength={4000} rows={4} value={input} onChange={event => setInput(event.target.value)} />
          <div className="actions"><button className="primary" disabled={working}>Run plugin</button></div>
          {output !== undefined && <pre className="tool-output">{output}</pre>}
        </form>
      </> : <p>No plugins activated. Staging and activation are offline maintenance operations.</p>}
    </section> : <section className="panel">
      <h2>Release selection</h2>
      <dl className="settings">
        <div><dt>Selected staged release</dt><dd>{registry.active ? registry.releases[registry.active]?.version : 'None'}</dd></div>
        <div><dt>Rollback release</dt><dd>{registry.previous ? registry.releases[registry.previous]?.version : 'None'}</dd></div>
      </dl>
      <p className="muted">Stop the runtime before activating, backing up, restoring or rolling back storage. Start a selected release with the offline maintenance launcher.</p>
      <details>
        <summary>Encrypted SQLite recovery</summary>
        <p>Use these commands from a local terminal with the runtime stopped. Choose a separate backup passphrase.</p>
        <pre className="tool-output">indus --home CURRENT_HOME backup-encrypted --backup-to BACKUP.indus</pre>
        <pre className="tool-output">indus --home NEW_HOME restore-encrypted --backup-from BACKUP.indus</pre>
        <p>The restore home must be empty of SQLite data. Keep the original home until you verify the restored workspace.</p>
      </details>
      <ul className="workspace-list">{Object.entries(registry.releases).map(([digest, release]) =>
        <li key={digest}><strong>{release.version}</strong><span>{release.channel}</span><code>{digest.slice(0, 12)}</code></li>)}</ul>
    </section>}
  </div>
}
