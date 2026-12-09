import {useEffect, useState} from 'react'
import {api, projectUrl} from './api'

type Goal = {id: string; state: string; revision: number; deadline?: number | null; specification: {objective: string; criteria: string[];
  steps: {id: string; role?: string | null; capability: string; depends_on: string[]}[]};
  results: Record<string, unknown>; history?: {state: string; detail: string; occurred_at: number}[]}

const activeStates = new Set(['PENDING', 'RUNNING', 'RETRYING'])
const reportCapabilities = [
  ['hardware', 'Hardware inventory'],
  ['memory', 'Conversation inventory'],
  ['summarize', 'Summarize evidence'],
  ['review', 'Review evidence structure'],
] as const

export function Goals({project, review}: {project: string; review?: string}) {
  const path = projectUrl(project) + '/goals'
  const [items, setItems] = useState<Goal[]>([])
  const [selected, select] = useState<Goal>()
  const [authorized, setAuthorized] = useState(false)
  const [objective, setObjective] = useState('')
  const [criteria, setCriteria] = useState('')
  const [capabilities, setCapabilities] = useState<string[]>(['hardware'])
  const [priority, setPriority] = useState(0)
  const [maxSeconds, setMaxSeconds] = useState(120)
  const [modelPlan, setModelPlan] = useState(false)
  const [busy, setBusy] = useState(false)
  const [edit, setEdit] = useState<{id: string; revision: number; steps: string}>()
  const [feedback, setFeedback] = useState('')
  const [useProjectContext, setUseProjectContext] = useState(false)
  const [useGoalContext, setUseGoalContext] = useState(false)
  const [error, setError] = useState('')
  const report = (failure: unknown) => setError(failure instanceof Error ? failure.message : 'Goal request failed')
  async function refresh() {
    setItems(await api<Goal[]>(path))
    if (selected) select(await api<Goal>(path + '/' + selected.id))
  }
  useEffect(() => {
    api<{authenticated: boolean}>('/api/auth/status').then(async status => {
      setAuthorized(status.authenticated)
      if (status.authenticated) {
        await refresh()
        if (review) select(await api<Goal>(path + '/' + review))
      }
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
          const checks = criteria.split('\n').map(text => text.trim()).filter(Boolean)
          if (!checks.length || checks.length > 12 || checks.some(text => text.length > 240)) {
            throw new Error('Enter 1 to 12 success criteria of up to 240 characters each')
          }
          const reports = capabilities.filter(name => name === 'hardware' || name === 'memory')
          if (!reports.length) throw new Error('Select at least one inventory capability')
          const created = await api<Goal>(path + (modelPlan ? '/plan' : ''), 'POST', {
            objective, criteria: checks, capabilities, priority, max_seconds: maxSeconds,
            ...(modelPlan && {use_context: useProjectContext}),
            ...(!modelPlan && {steps: capabilities.map(capability => ({
              id: capability, capability, depends_on: reports.some(report => report === capability) ? [] : reports,
            }))}),
          })
          setItems(current => [created, ...current])
          select(await api<Goal>(path + '/' + created.id))
          setObjective('')
          setCriteria('')
          setUseProjectContext(false)
        })
      }}>
        <label>Objective <input required maxLength={1000} value={objective} onChange={e => setObjective(e.target.value)} /></label>
        <label>Success criteria, one per line <textarea required rows={3} maxLength={2891} value={criteria}
          onChange={e => setCriteria(e.target.value)} /></label>
        <fieldset><legend>Read-only capabilities</legend>
          {reportCapabilities.map(([name, label]) => <label key={name}>
            <input type="checkbox" checked={capabilities.includes(name)} onChange={event =>
              setCapabilities(current => event.target.checked ? [...current, name] : current.filter(item => item !== name))
            } />{label}
          </label>)}
        </fieldset>
        <label>Priority <input type="number" min={0} max={10} required value={priority}
          onChange={event => setPriority(event.target.valueAsNumber)} /></label>
        <label>Execution time limit (seconds) <input type="number" min={5} max={1200} required value={maxSeconds}
          onChange={event => setMaxSeconds(event.target.valueAsNumber)} /></label>
        <label><input type="checkbox" checked={modelPlan} onChange={e => setModelPlan(e.target.checked)} />
          Ask the local model to propose the steps</label>
        {modelPlan && <label><input type="checkbox" checked={useProjectContext}
          onChange={event => setUseProjectContext(event.target.checked)} />
          Include saved project notes in the initial plan</label>}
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
        setUseGoalContext(false)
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
              await api(path + '/' + selected.id + '/replan', 'POST', {
                revision: selected.revision, feedback, use_context: useGoalContext,
              })
              setFeedback('')
              setUseGoalContext(false)
              await refresh()
            })
          }}>
            <label>Feedback for the local model <input required maxLength={400} value={feedback}
              onChange={event => setFeedback(event.target.value)} /></label>
            <label><input type="checkbox" checked={useGoalContext}
              onChange={event => setUseGoalContext(event.target.checked)} />
              Include saved project and goal notes for this replan</label>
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
