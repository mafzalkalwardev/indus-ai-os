import {useEffect, useState} from 'react'
import {api, projectUrl} from './api'

type Goal = {id: string; state: string; revision: number; specification: {objective: string; criteria: string[];
  steps: {id: string; role?: string | null; capability: string; depends_on: string[]}[]};
  results: Record<string, unknown>; history?: {state: string; detail: string}[]}

export function Goals({project}: {project: string}) {
  const path = projectUrl(project) + '/goals'
  const [items, setItems] = useState<Goal[]>([])
  const [selected, select] = useState<Goal>()
  const [authorized, setAuthorized] = useState(false)
  const [objective, setObjective] = useState('')
  const [criterion, setCriterion] = useState('')
  const [capability, setCapability] = useState('hardware')
  const [modelPlan, setModelPlan] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const report = (failure: unknown) => setError(failure instanceof Error ? failure.message : 'Goal request failed')
  async function refresh() {
    setItems(await api<Goal[]>(path))
    if (selected) select(await api<Goal>(path + '/' + selected.id))
  }
  useEffect(() => {
    api<{authenticated: boolean}>('/api/auth/status').then(async status => {
      setAuthorized(status.authenticated)
      if (status.authenticated) await refresh()
    }).catch(report)
  }, [])
  async function act(operation: () => Promise<void>) {
    setBusy(true)
    setError('')
    try { await operation() } catch (error) { report(error) }
    finally { setBusy(false) }
  }
  const controls = selected ? [
    ...(selected.state === 'WAITING_FOR_APPROVAL' ? [['approve', 'Approve plan']] : []),
    ...(['PENDING', 'RUNNING', 'RETRYING'].includes(selected.state) ? [['pause', 'Pause']] : []),
    ...(selected.state === 'PAUSED' ? [['resume', 'Resume']] : []),
    ...(selected.state === 'VERIFYING' ? [['verify-pass', 'Confirm criteria met'], ['verify-fail', 'Reject evidence']] : []),
    ...(!['COMPLETED', 'FAILED', 'CANCELLED'].includes(selected.state) ? [['cancel', 'Cancel']] : []),
  ] : []

  return <section className="panel">
    {error && <p className="error" role="alert">{error}</p>}
    {!authorized ? <p>Sign in with a configured owner account to manage goals.</p> : <>
      <form className="composer" onSubmit={event => {
        event.preventDefault()
        void act(async () => {
          const created = await api<Goal>(path + (modelPlan ? '/plan' : ''), 'POST', {
            objective, criteria: [criterion], capabilities: [capability],
            ...(!modelPlan && {steps: [{id: 'collect', capability}]}),
          })
          setItems(current => [created, ...current])
          select(await api<Goal>(path + '/' + created.id))
          setObjective('')
          setCriterion('')
        })
      }}>
        <label>Objective <input required maxLength={1000} value={objective} onChange={e => setObjective(e.target.value)} /></label>
        <label>Success criterion <input required maxLength={240} value={criterion} onChange={e => setCriterion(e.target.value)} /></label>
        <label>Read-only capability <select value={capability} onChange={e => setCapability(e.target.value)}>
          <option value="hardware">Hardware inventory</option><option value="memory">Conversation inventory</option>
        </select></label>
        <label><input type="checkbox" checked={modelPlan} onChange={e => setModelPlan(e.target.checked)} />
          Ask the local model to propose the steps</label>
        <div className="actions">
          <button disabled={busy}>Create goal</button>
          <button type="button" disabled={busy} onClick={() => act(refresh)}>Refresh goals</button>
          <button type="button" disabled={busy} onClick={() => act(async () => {
            await api('/api/goals/emergency-stop', 'POST')
            await refresh()
          })}>Pause all running goals</button>
        </div>
      </form>
      <ul>{items.map(item => <li key={item.id}><button disabled={busy} onClick={() => act(async () => {
        select(await api<Goal>(path + '/' + item.id))
      })}>{item.specification.objective} · {item.state}</button></li>)}</ul>
      {selected && <section>
        <h2>{selected.specification.objective}</h2>
        <p role="status">{selected.state}</p>
        <ul>{selected.specification.criteria.map((criterion, index) => <li key={index}>{criterion}</li>)}</ul>
        <ol>{selected.specification.steps.map(step => <li key={step.id}>
          {step.id} · {step.role ? step.role + ' · ' : ''}{step.capability}{step.depends_on.length ? ' · after ' + step.depends_on.join(', ') : ''}
        </li>)}</ol>
        <ol>{selected.history?.map((event, index) => <li key={index}>{event.state} · {event.detail}</li>)}</ol>
        <pre>{JSON.stringify(selected.results, null, 2)}</pre>
        <div className="actions">{controls.map(([action, label]) => <button key={action} disabled={busy}
          onClick={() => act(async () => {
            await api(path + '/' + selected.id + '/transition', 'POST', {action, revision: selected.revision})
            await refresh()
          })}>{label}</button>)}</div>
      </section>}
    </>}
  </section>
}
