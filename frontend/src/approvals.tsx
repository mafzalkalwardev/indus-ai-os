import {useEffect, useState} from 'react'
import {api, projectUrl} from './api'
import {ToolPreview, ToolResult, type ToolProposal} from './tools'

const reviewRoutes = {goal: 'goals', task: 'agents', business: 'business', patch: 'developer'}
const labels = {goal: 'Goal plan', task: 'Task', business: 'Business proposal', patch: 'Developer patch'}
type Approval = {id: string; title: string; kind: keyof typeof reviewRoutes; workspace?: string}
type Inbox = {items: Approval[]; has_more: boolean}

export function Approvals({project}: {project: string}) {
  const [offset, setOffset] = useState(0)
  const [inbox, setInbox] = useState<Inbox>()
  const [error, setError] = useState('')

  useEffect(() => {
    let current = true
    setInbox(undefined)
    setError('')
    api<Inbox>(projectUrl(project) + '/approvals?offset=' + offset).then(result => {
      if (current) setInbox(result)
    }).catch(failure => {
      if (current) setError(failure.message)
    })
    return () => { current = false }
  }, [project, offset])

  return <div className="voice-layout">
    <section className="panel" aria-label="Pending approvals">
      {error && <p role="alert" className="error">{error}</p>}
      {!error && !inbox && <p role="status">Loading pending approvals…</p>}
      {inbox && !inbox.items.length && <p>No pending approvals on this page.</p>}
      {inbox && !!inbox.items.length && <ul>
        {inbox.items.map(item => <li key={item.kind + item.id}>
          <a href={'#' + reviewRoutes[item.kind] + '?' + new URLSearchParams({
            review: item.id, ...(item.workspace && {workspace: item.workspace}),
          })}>
            {labels[item.kind]} · {item.title}
          </a>
        </li>)}
      </ul>}
      <div className="actions">
        {offset > 0 && <button onClick={() => setOffset(offset - 50)}>Previous page</button>}
        {inbox?.has_more && <button onClick={() => setOffset(offset + 50)}>Next page</button>}
      </div>
    </section>
    <PendingTools project={project} />
  </div>
}

function PendingTools({project}: {project: string}) {
  const endpoint = '/api/tools/' + encodeURIComponent(project)
  const [items, setItems] = useState<ToolProposal[]>()
  const [loadError, setLoadError] = useState('')
  const [actionError, setActionError] = useState('')
  const [result, setResult] = useState<Record<string, unknown>>()
  const [busy, setBusy] = useState(false)

  async function refresh() {
    setLoadError('')
    try {
      setItems((await api<{items: ToolProposal[]}>(endpoint + '/pending')).items)
    } catch (failure) {
      setItems(undefined)
      setLoadError(failure instanceof Error ? failure.message : 'Could not load tool previews')
    }
  }

  useEffect(() => { void refresh() }, [])

  async function decide(proposal: ToolProposal, operation: 'execute' | 'discard') {
    setBusy(true)
    setActionError('')
    setResult(undefined)
    try {
      setResult(await api<Record<string, unknown> | undefined>(endpoint + '/' + operation, 'POST',
        {token: proposal.token}))
    } catch (failure) {
      setActionError(failure instanceof Error ? failure.message : 'Tool request failed')
    } finally {
      await refresh()
      setBusy(false)
    }
  }

  return <section className="panel" aria-label="Pending tool requests">
    <h2>Pending tool requests</h2>
    {loadError && <p role="alert" className="error">{loadError}</p>}
    {actionError && <p role="alert" className="error">{actionError}</p>}
    {!loadError && !items && <p role="status">Loading tool previews…</p>}
    {items?.length === 0 && <p>No pending tool requests for this session.</p>}
    {items?.map(proposal => <section key={proposal.token} className="composer">
      <ToolPreview proposal={proposal} />
      <div className="actions">
        <button className="primary" disabled={busy} onClick={() => decide(proposal, 'execute')}>Approve and run</button>
        <button disabled={busy} onClick={() => decide(proposal, 'discard')}>Discard proposal</button>
      </div>
    </section>)}
    {result && <ToolResult result={result} />}
    <div className="actions">
      <button disabled={busy} onClick={() => refresh()}>Refresh tool requests</button>
      <a href="#terminal">Open Terminal</a>
    </div>
  </section>
}
