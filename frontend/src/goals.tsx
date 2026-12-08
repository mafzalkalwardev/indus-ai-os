import {useEffect, useState} from 'react'
import {api, projectUrl} from './api'

type Goal = {id: string; state: string; revision: number; deadline?: number | null; specification: {objective: string; criteria: string[];
  steps: {id: string; role?: string | null; capability: string; depends_on: string[]}[]};
  results: Record<string, unknown>; history?: {state: string; detail: string; occurred_at: number}[]}

const activeStates = new Set(['PENDING', 'RUNNING', 'RETRYING'])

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
  const [edit, setEdit] = useState<{id: string; revision: number; steps: string}>()
  const [feedback, setFeedback] = useState('')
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
  const selectedId = selected?.id
  const selectedState = selected?.state
  useEffect(() => {
    if (!selectedId || !selectedState || !activeStates.has(selectedState)) return
    let active = true
    let timer: number
    const poll = async () => {
      try {
        const latest = await api<Goal>(path + '/' + selectedId)
        if (!active) return
        select(current => current?.id === latest.id && current.revision <= latest.revision ? latest : current)
        setItems(current => current.map(item => item.id === latest.id && item.revision <= latest.revision ? latest : item))
      } catch (failure) {
        if (active) report(failure)
      } finally {
        if (active) timer = window.setTimeout(poll, 1500)
      }
    }
    timer = window.setTimeout(poll, 1500)
    return () => { active = false; window.clearTimeout(timer) }
  }, [path, selectedId, selectedState])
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
        setEdit(undefined)
        setFeedback('')
        select(await api<Goal>(path + '/' + item.id))
      })}>{item.specification.objective} · {item.state}</button></li>)}</ul>
      {selected && <section>
        <h2>{selected.specification.objective}</h2>
        <p role="status">{selected.state}</p>
        <ul>{selected.specification.criteria.map((criterion, index) => <li key={index}>{criterion}</li>)}</ul>
        <ol>{selected.specification.steps.map(step => <li key={step.id}>
          {step.id} · {step.role ? step.role + ' · ' : ''}{step.capability}{step.depends_on.length ? ' · after ' + step.depends_on.join(', ') : ''}
        </li>)}</ol>
        {selected.state === 'WAITING_FOR_APPROVAL' && (edit?.id === selected.id ?
          <form className="composer" onSubmit={event => {
            event.preventDefault()
            void act(async () => {
              const steps: unknown = JSON.parse(edit.steps)
              if (!Array.isArray(steps)) throw new Error('Enter an array of plan steps')
              await api(path + '/' + edit.id + '/plan', 'PUT', {steps, revision: edit.revision})
              setEdit(undefined)
              await refresh()
            })
          }}>
            <label>Plan steps (JSON) <textarea rows={10} maxLength={16000} value={edit.steps}
              onChange={event => setEdit({...edit, steps: event.target.value})} /></label>
            <div className="actions"><button disabled={busy}>Save plan changes</button>
              <button type="button" disabled={busy} onClick={() => setEdit(undefined)}>Discard changes</button></div>
          </form> :
          <button disabled={busy} onClick={() => setEdit({id: selected.id, revision: selected.revision,
            steps: JSON.stringify(selected.specification.steps, null, 2)})}>Edit plan</button>)}
        {(selected.state === 'WAITING_FOR_APPROVAL' || (selected.state === 'FAILED' &&
          selected.deadline !== undefined && selected.deadline !== null && selected.deadline > Date.now() / 1000)) &&
          edit?.id !== selected.id &&
          <form className="composer" onSubmit={event => {
            event.preventDefault()
            void act(async () => {
              await api(path + '/' + selected.id + '/replan', 'POST', {revision: selected.revision, feedback})
              setFeedback('')
              await refresh()
            })
          }}>
            <label>Feedback for the local model <input required maxLength={400} value={feedback}
              onChange={event => setFeedback(event.target.value)} /></label>
            <button disabled={busy || !feedback.trim()}>
              {selected.state === 'FAILED' ? 'Request recovery plan' : 'Request revised plan'}
            </button>
          </form>}
        <h3>Execution history</h3>
        <p>{Object.keys(selected.results).length} of {selected.specification.steps.length} steps recorded</p>
        <ol>{selected.history?.map((event, index) => <li key={index}>
          <time dateTime={new Date(event.occurred_at * 1000).toISOString()}>
            {new Date(event.occurred_at * 1000).toLocaleTimeString()}
          </time>{' · '}{event.state} · {event.detail}
        </li>)}</ol>
        <pre>{JSON.stringify(selected.results, null, 2)}</pre>
        <div className="actions">{controls.map(([action, label]) => <button key={action} disabled={busy || edit?.id === selected.id}
          onClick={() => act(async () => {
            await api(path + '/' + selected.id + '/transition', 'POST', {action, revision: selected.revision})
            await refresh()
          })}>{label}</button>)}</div>
      </section>}
    </>}
  </section>
}
