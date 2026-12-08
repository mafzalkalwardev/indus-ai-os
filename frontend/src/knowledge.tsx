import {useEffect, useState} from 'react'
import {api, projectUrl} from './api'

type Document = {id: string; title: string; uri: string | null; filename: string | null; excerpt?: string; body?: string; citation?: number}
type Project = {id: string; name: string; description: string}

export function Projects({active, select}: {active: string; select: (id: string) => void}) {
  const [items, setItems] = useState<Project[]>([])
  const [editing, setEditing] = useState<Project>()
  const [error, setError] = useState('')
  const refresh = () => api<Project[]>('/api/projects').then(setItems)
  useEffect(() => { refresh().catch(error => setError(error.message)) }, [])
  return <div className="voice-layout">
    {error && <p role="alert" className="error">{error}</p>}
    <section className="panel">
      <h2>Workspaces</h2>
      <ul className="workspace-list">{items.map(item => <li key={item.id}>
        <div><strong>{item.name}</strong> <small>{item.id}</small><p>{item.description}</p></div>
        <div className="actions">
          <button onClick={() => select(item.id)} disabled={active === item.id}>{active === item.id ? 'Active' : 'Select'}</button>
          <button onClick={() => setEditing(item)}>Edit</button>
        </div>
      </li>)}</ul>
    </section>
    <form className="panel composer" key={editing?.id ?? 'new'} onSubmit={async event => {
      event.preventDefault()
      const data = new FormData(event.currentTarget)
      const id = String(data.get('id'))
      setError('')
      try {
        await api(projectUrl(id), 'PUT', {name: String(data.get('name')), description: String(data.get('description'))})
        await refresh()
        setEditing(undefined)
        select(id)
      } catch (error) { setError(error instanceof Error ? error.message : 'Project could not be saved') }
    }}>
      <h2>{editing ? 'Edit workspace' : 'Create workspace'}</h2>
      <input name="id" aria-label="Project ID" placeholder="Project ID" pattern="[A-Za-z0-9_\-]{1,80}"
        maxLength={80} defaultValue={editing?.id ?? ''} readOnly={!!editing} required />
      <input name="name" aria-label="Project name" placeholder="Project name" maxLength={100}
        defaultValue={editing?.name ?? ''} required />
      <textarea name="description" aria-label="Description" placeholder="Description" rows={3} maxLength={500}
        defaultValue={editing?.description ?? ''} />
      <div className="actions">
        <button className="primary">{editing ? 'Save workspace' : 'Create workspace'}</button>
        {editing && <button type="button" onClick={() => setEditing(undefined)}>Cancel edit</button>}
      </div>
    </form>
  </div>
}

export function Knowledge({project, research = false}: {project: string; research?: boolean}) {
  const endpoint = projectUrl(project) + '/knowledge'
  const [docs, setDocs] = useState<Document[]>([])
  const [detail, setDetail] = useState<Document>()
  const [query, setQuery] = useState('')
  const [text, setText] = useState('')
  const [title, setTitle] = useState('')
  const [url, setUrl] = useState('')
  const [filename, setFilename] = useState('')
  const [offset, setOffset] = useState(0)
  const [searchResult, setSearchResult] = useState(false)
  const [network, setNetwork] = useState(false)
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)

  async function refresh(start = 0) {
    setDocs(await api<Document[]>(endpoint + '?offset=' + start))
    setOffset(start)
    setSearchResult(false)
  }

  function report(error: unknown) {
    setError(error instanceof Error ? error.message : 'Document request failed')
  }

  useEffect(() => {
    if (!research) refresh().catch(report)
    else api<{network_tools_enabled: boolean}>('/api/runtime')
      .then(data => setNetwork(data.network_tools_enabled)).catch(report)
  }, [])

  async function run(fn: () => Promise<void>) {
    setPending(true)
    setError('')
    try { await fn() } catch (error) { report(error) }
    finally { setPending(false) }
  }

  return <div className="voice-layout">
    {error && <p role="alert" className="error">{error}</p>}
    <form className="panel actions" onSubmit={event => {
      event.preventDefault()
      void run(async () => {
        const q = '?' + new URLSearchParams({q: query})
        setDocs(research ? (await api<{citations: Document[]}>(endpoint + '/report' + q)).citations
          : await api<Document[]>(endpoint + '/search' + q))
        setSearchResult(true)
        setDetail(undefined)
      })
    }}>
      <input aria-label="Document query" value={query} onChange={event => setQuery(event.target.value)}
        placeholder="Search indexed documents" maxLength={200} required />
      <button className="primary" disabled={pending}>{research ? 'Find citations' : 'Search'}</button>
      {!research && searchResult && <button type="button" onClick={() => run(() => refresh())}>All documents</button>}
    </form>
    {(!research || searchResult) && <section className="panel">
      <h2>{research ? 'Cited excerpts' : 'Documents'}</h2>
      {docs.length ? <ul className="workspace-list">
        {docs.map(document => <li key={document.id}>
          <div><strong>{document.citation ? `[${document.citation}] ` : ''}{document.title}</strong>
            {document.filename && <p className="muted">{document.filename}</p>}
            {document.excerpt && <p>{document.excerpt}</p>}
            {document.uri && <a href={document.uri} target="_blank" rel="noreferrer">Open original source</a>}</div>
          <button disabled={pending} onClick={() => run(async () => setDetail(
            await api<Document>(endpoint + '/' + document.id),
          ))}>View</button>
        </li>)}
      </ul> : <p className="muted">No matching documents.</p>}
      {!searchResult && (offset > 0 || docs.length >= 40) && <div className="actions">
        <button disabled={pending || offset === 0} onClick={() => run(() => refresh(offset - 40))}>Previous</button>
        <button disabled={pending || docs.length < 40} onClick={() => run(() => refresh(offset + 40))}>Next</button>
      </div>}
    </section>}
    {detail && <section className="panel">
      <h2>{detail.title}</h2>
      <pre className="tool-output">{detail.body}</pre>
      {!research && <button disabled={pending} onClick={() => {
        if (window.confirm('Delete this indexed document?')) void run(async () => {
          await api(endpoint + '/' + detail.id, 'DELETE')
          setDetail(undefined)
          await refresh()
        })
      }}>Delete document</button>}
    </section>}
    {(!research || network) && <form className="panel composer" onSubmit={event => {
      event.preventDefault()
      void run(async () => {
        if (research) {
          setDetail(await api<Document>(endpoint + '/web', 'POST', {title, url}))
        } else {
          await api(endpoint, 'POST', {title, text, source: url || null, filename: filename || null})
          setText('')
          setFilename('')
          await refresh()
        }
        setTitle('')
        setUrl('')
      })
    }}>
      <h2>{research ? 'Import approved HTTPS source' : 'Index document'}</h2>
      <input aria-label="Document title" placeholder="Document title" required maxLength={160} value={title}
        onChange={event => setTitle(event.target.value)} />
      <input aria-label="Source URL" type="url" placeholder={research ? 'Approved HTTPS URL' : 'Optional source URL'}
        required={research} maxLength={2048} value={url} onChange={event => setUrl(event.target.value)} />
      {!research && <>
        <input type="file" accept=".txt,.md,text/plain,text/markdown" aria-label="Index a local text file"
          onChange={event => {
            const input = event.target
            const file = input.files?.[0]
            if (file && file.size <= 262144) {
              file.text().then(body => {
                setText(body)
                setTitle(file.name.slice(0, 160))
                setFilename(file.name.slice(0, 160))
              }).catch(report)
            } else if (file) setError('Choose a UTF-8 text file up to 256 KiB.')
            input.value = ''
          }} />
        <textarea aria-label="Document text" placeholder="Paste or load UTF-8 text" rows={7} maxLength={262144}
          value={text} onChange={event => setText(event.target.value)} required />
      </>}
      <div className="actions"><button className="primary" disabled={pending}>{research ? 'Import source' : 'Index document'}</button></div>
    </form>}
  </div>
}
