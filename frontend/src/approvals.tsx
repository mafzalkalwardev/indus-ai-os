import {useEffect, useState} from 'react'
import {api, projectUrl} from './api'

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

  return <section className="panel" aria-label="Pending approvals">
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
}
