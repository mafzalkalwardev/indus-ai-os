import {useEffect, useState} from 'react'
import {api, projectUrl} from './api'

type Workspace = {id: string; name: string; revision: number; editable: string[]; files: Record<string, string>}
type Item = Pick<Workspace, 'id' | 'name' | 'revision'>
type Proposal = {id: string; base: number; summary: string; diff: string}

export function Developer({project, review}: {project: string; review?: {workspace: string; proposal: string}}) {
  const url = projectUrl(project) + '/developer'
  const [items, setItems] = useState<Item[]>([])
  const [workspace, setWorkspace] = useState<Workspace>()
  const [proposal, setProposal] = useState<Proposal>()
  const [name, setName] = useState('')
  const [path, setPath] = useState('main.py')
  const [code, setCode] = useState('')
  const [objective, setObjective] = useState('')
  const [search, setSearch] = useState('')
  const [revision, setRevision] = useState(0)
  const [checks, setChecks] = useState<unknown>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function run(action: () => Promise<void>) {
    setBusy(true)
    setError('')
    try { await action() }
    catch (failure) { setError(failure instanceof Error ? failure.message : 'Workspace operation failed') }
    finally { setBusy(false) }
  }
  const refresh = async () => setItems(await api<Item[]>(url))
  useEffect(() => {
    void run(async () => {
      await refresh()
      if (!review) return
      const reviewUrl = url + '/' + review.workspace
      const [snapshot, patch] = await Promise.all([
        api<Workspace>(reviewUrl), api<Proposal>(reviewUrl + '/proposals/' + review.proposal),
      ])
      show(snapshot)
      if (snapshot.revision !== patch.base) throw new Error('Workspace changed while loading the patch')
      setProposal(patch)
    })
  }, [])
  function show(value: Workspace) {
    setWorkspace(value)
    setProposal(undefined)
    setChecks(undefined)
    const first = value.editable[0]
    setPath(first)
    setCode(value.files[first] ?? '')
  }
  const activeUrl = workspace ? url + '/' + workspace.id : ''

  return <section className="panel">
    {error && <p className="error" role="alert">{error}</p>}
    <form className="composer" onSubmit={event => {
      event.preventDefault()
      void run(async () => {
        show(await api<Workspace>(url, 'POST', {name, files: {[path]: code}, editable: [path]}))
        await refresh()
      })
    }}>
      {!workspace && <>
        <label>Workspace name <input value={name} onChange={e => setName(e.target.value)} required maxLength={80} /></label>
        <label>File path <input value={path} onChange={e => setPath(e.target.value)} required maxLength={160} /></label>
        <label>Source text <textarea value={code} onChange={e => setCode(e.target.value)} maxLength={32768} /></label>
        <div><button disabled={busy}>Import disposable snapshot</button></div>
      </>}
    </form>
    <ul>{items.map(item => <li key={item.id}><button disabled={busy} onClick={() => run(async () => {
      show(await api<Workspace>(url + '/' + item.id))
    })}>{item.name} · r{item.revision}</button></li>)}</ul>
    {workspace && <>
      <h2>{workspace.name} · r{workspace.revision}</h2>
      <label>Search snapshot <input value={search} onChange={e => setSearch(e.target.value)} /></label>
      {Object.entries(workspace.files).filter(([name, source]) => name.includes(search) || source.includes(search))
        .map(([name, source]) => <details key={name}><summary>{name}</summary><pre>{source}</pre></details>)}
      <div className="composer">
        <label>Approved edit path <select value={path} onChange={e => {
          setPath(e.target.value)
          setCode(workspace.files[e.target.value] ?? '')
        }}>{workspace.editable.map(path => <option key={path}>{path}</option>)}</select></label>
        <label>Replacement text <textarea value={code} onChange={e => setCode(e.target.value)} maxLength={32768} /></label>
        <div className="actions">
          <button disabled={busy} onClick={() => run(async () => {
            setProposal(await api<Proposal>(activeUrl + '/proposals', 'POST', {
              base: workspace.revision, summary: 'Owner supplied text replacement', edits: {[path]: code},
            }))
          })}>Preview replacement</button>
          <button disabled={busy} onClick={() => run(async () => setChecks(await api(activeUrl + '/check')))}>Check Python syntax</button>
        </div>
        <label>Model patch objective <input value={objective} maxLength={1000} onChange={e => setObjective(e.target.value)} /></label>
        <div><button disabled={busy || !objective.trim()} onClick={() => run(async () => {
          setProposal(await api<Proposal>(activeUrl + '/plan', 'POST', {objective}))
        })}>Request model patch</button></div>
        <label>Revision to restore <input type="number" min={0} max={workspace.revision}
          value={revision} onChange={e => setRevision(Number(e.target.value))} /></label>
        <div><button disabled={busy} onClick={() => run(async () => {
          show(await api<Workspace>(activeUrl + '/restore', 'POST', {revision, current: workspace.revision}))
          await refresh()
        })}>Restore as new revision</button></div>
      </div>
      {proposal && <section>
        <h3>{proposal.summary}</h3><pre>{proposal.diff}</pre>
        <button disabled={busy} onClick={() => run(async () => {
          show(await api<Workspace>(activeUrl + '/proposals/' + proposal.id + '/apply', 'POST'))
          await refresh()
        })}>Approve and apply patch</button>
      </section>}
      {checks !== undefined && <pre>{JSON.stringify(checks, null, 2)}</pre>}
    </>}
  </section>
}
