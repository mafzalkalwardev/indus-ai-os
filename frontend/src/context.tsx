import {useEffect, useState} from 'react'
import {api, projectUrl} from './api'

type Note = {id: string; kind: string; body: string; goal_id: string | null; conversation_id: string | null;
  expires_at: number | null}
type Summary = {excerpts: {role: string; excerpt: string}[]}

export function ContextNotes({project}: {project: string}) {
  const url = projectUrl(project) + '/context'
  const [notes, setNotes] = useState<Note[]>([])
  const [query, setQuery] = useState('')
  const [kind, setKind] = useState('project')
  const [body, setBody] = useState('')
  const [goal, setGoal] = useState('')
  const [source, setSource] = useState('')
  const [summary, setSummary] = useState<Summary>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function refresh(q = query, scope = goal) {
    const params = new URLSearchParams({q, ...(scope ? {goal: scope} : {})})
    setNotes(await api<Note[]>(url + '?' + params))
  }
  async function run(action: () => Promise<void>) {
    setBusy(true)
    setError('')
    try { await action() }
    catch (failure) { setError(failure instanceof Error ? failure.message : 'Context operation failed') }
    finally { setBusy(false) }
  }
  useEffect(() => { void run(() => refresh()) }, [])

  return <section className="panel">
    {error && <p className="error" role="alert">{error}</p>}
    <form className="composer" onSubmit={event => {
      event.preventDefault()
      void run(async () => {
        await api(url, 'POST', {kind, body, goal_id: kind === 'goal' ? goal : null,
          conversation_id: kind === 'preference' ? null : source || null})
        setBody('')
        await refresh()
      })
    }}>
      <label>Note type <select value={kind} onChange={e => setKind(e.target.value)}>
        <option value="project">Long-term project</option><option value="working">Working memory (one hour)</option>
        <option value="goal">Goal-specific</option><option value="preference">User preference</option>
      </select></label>
      <label>Goal ID for scope <input value={goal} maxLength={32} onChange={e => setGoal(e.target.value)}
        required={kind === 'goal'} /></label>
      <label>Conversation ID for provenance <input value={source} maxLength={32}
        disabled={kind === 'preference'} onChange={e => setSource(e.target.value)} /></label>
      <label>Context note <textarea required value={body} maxLength={4096} onChange={e => setBody(e.target.value)} /></label>
      <div className="actions">
        <button disabled={busy}>Save note</button>
        <button type="button" disabled={busy || !/^[a-f0-9]{32}$/.test(source)} onClick={() => run(async () => {
          setSummary(await api<Summary>(url + '/summary/' + source))
        })}>Preview conversation summary</button>
      </div>
    </form>
    {summary && <ul>{summary.excerpts.map((item, index) => <li key={index}>{item.role}: {item.excerpt}</li>)}</ul>}
    <label>Search notes <input value={query} maxLength={200} onChange={e => setQuery(e.target.value)} /></label>
    <div className="actions">
      <button disabled={busy} onClick={() => run(() => refresh())}>Find notes</button>
      <button disabled={busy} onClick={() => run(async () => {
        await api(url + '/purge', 'POST')
        await refresh()
      })}>Remove expired notes</button>
    </div>
    <ul>{notes.map(note => <li key={note.id}>
      <strong>{note.kind}</strong><p>{note.body}</p>
      {note.goal_id && <p>Goal: {note.goal_id}</p>}
      {note.conversation_id && <p>Conversation: {note.conversation_id}</p>}
      {note.expires_at && <p>Expires {new Date(note.expires_at * 1000).toLocaleString()}</p>}
      <button disabled={busy} onClick={() => run(async () => {
        if (!window.confirm('Delete this context note?')) return
        await api(url + '/' + note.id, 'DELETE')
        await refresh()
      })}>Delete note</button>
    </li>)}</ul>
  </section>
}
