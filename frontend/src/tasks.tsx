import {useEffect, useState} from 'react'
import {api, projectUrl} from './api'

type Recipe = {id: string; steps: string[]}
type Role = {id: string; name: string; permitted_tools: string[]; instructions: string; expected_output: string;
  model_preference: string; limits: {parallel: number; timeout_seconds: number}}
type Job = {id: string; recipe: string; status: string; results: Record<string, unknown>;
  events?: {event: string; detail: string; at: string}[]}
type Schedule = {id: string; recipe: string; next_at: number; enabled: number}
const label = (id: string) => id.replace('-', ' ')

export function Tasks({project, workflows, review}: {project: string; workflows: boolean; review?: string}) {
  const local = projectUrl(project)
  const [recipes, setRecipes] = useState<Recipe[]>([])
  const [jobs, setJobs] = useState<Job[]>([])
  const [schedules, setSchedules] = useState<Schedule[]>([])
  const [selection, setSelection] = useState<Job>()
  const [recipe, setRecipe] = useState('workspace-report')
  const [interval, setInterval] = useState(60)
  const [error, setError] = useState('')
  const [working, setWorking] = useState(false)
  const [canPlan, setCanPlan] = useState(false)
  const [roles, setRoles] = useState<Role[]>([])
  const [goal, setGoal] = useState('')

  function report(error: unknown) {
    setError(error instanceof Error ? error.message : 'Could not process this request')
  }

  async function refresh() {
    if (workflows) setSchedules(await api<Schedule[]>(local + '/schedules'))
    else {
      setJobs(await api<Job[]>(local + '/tasks'))
      if (selection) setSelection(await api<Job>(local + '/tasks/' + selection.id))
    }
  }

  useEffect(() => {
    api<Recipe[]>('/api/workflows').then(setRecipes).catch(report)
    if (!workflows) api<{authenticated: boolean}>('/api/auth/status')
      .then(async value => {
        setCanPlan(value.authenticated)
        if (value.authenticated) setRoles(await api<Role[]>('/api/agent-roles'))
      }).catch(report)
    refresh().then(async () => {
      if (!workflows && review) {
        const requested = await api<Job>(local + '/tasks/' + review)
        setSelection(requested)
        setJobs(current => current.some(job => job.id === review) ? current : [requested, ...current])
      }
    }).catch(report)
  }, [])

  async function operate(action: () => Promise<unknown>) {
    setWorking(true)
    setError('')
    try {
      await action()
      await refresh()
    } catch (error) {
      report(error)
    } finally {
      setWorking(false)
    }
  }

  return <div className="voice-layout">
    {error && <p className="error" role="alert">{error}</p>}
    {!!roles.length && <section className="panel">
      <h2>Registered roles</h2>
      {roles.map(role => <details key={role.id}>
        <summary>{role.name}</summary>
        <p>{role.instructions} Output: {role.expected_output}.</p>
        <p>Capabilities: {role.permitted_tools.join(', ')}. Timeout: {role.limits.timeout_seconds}s.</p>
        <p>{role.model_preference}</p>
      </details>)}
    </section>}
    <section className="panel">
      <form className="actions" onSubmit={event => {
        event.preventDefault()
        if (workflows) {
          if (window.confirm('Run this local workflow on a recurring schedule while INDUS AI OS is open?')) {
            void operate(() => api(local + '/schedules', 'POST', {recipe, interval_seconds: interval, approved: true}))
          }
        } else void operate(() => api(local + '/tasks', 'POST', {recipe, key: crypto.randomUUID()}))
      }}>
        <select aria-label="Workflow" value={recipe} onChange={event => setRecipe(event.target.value)}>
          {recipes.map(item => <option value={item.id} key={item.id}>{label(item.id)}</option>)}
        </select>
        {workflows && <label>Interval in seconds <input type="number" min={60} max={2592000} required
          value={interval} onChange={event => setInterval(Number(event.target.value))} /></label>}
        <button className="primary" disabled={working || !recipes.length}>{workflows ? 'Set schedule' : 'Request task'}</button>
        <button type="button" disabled={working} onClick={() => operate(refresh)}>Refresh</button>
      </form>
      {!!recipes.length && <p className="muted">{recipes.find(item => item.id === recipe)?.steps.join(' → ')}</p>}
    </section>
    {canPlan && <section className="panel">
      <form className="composer" onSubmit={event => {
        event.preventDefault()
        void operate(async () => {
          await api(local + '/tasks/plan', 'POST', {goal, key: crypto.randomUUID()})
          setGoal('')
        })
      }}>
        <label>Goal for a local report <input maxLength={400} required value={goal}
          onChange={event => setGoal(event.target.value)} /></label>
        <div className="actions"><button disabled={working || !goal.trim()}>Propose workflow</button></div>
      </form>
    </section>}
    <section className="panel">
      <h2>{workflows ? 'Schedules' : 'Task queue'}</h2>
      <div className="table-scroll"><table>
        <thead><tr><th scope="col">Workflow</th><th scope="col">Status</th><th scope="col">Actions</th></tr></thead>
        <tbody>{workflows ? schedules.map(item => <tr key={item.id}>
          <th scope="row">{label(item.recipe)}</th>
          <td>{item.enabled ? new Date(item.next_at * 1000).toLocaleString() : 'Disabled'}</td>
          <td>{!!item.enabled && <button disabled={working}
            onClick={() => operate(() => api(local + '/schedules/' + item.id, 'DELETE'))}>Disable</button>}</td>
        </tr>) : jobs.map(job => <tr key={job.id}>
          <th scope="row">{label(job.recipe)}</th><td>{job.status}</td>
          <td className="actions">
            <button disabled={working} onClick={() => operate(async () => {
              setSelection(await api<Job>(local + '/tasks/' + job.id))
            })}>View details</button>
            {job.status === 'approval' && <button disabled={working}
              onClick={() => operate(() => api(local + '/tasks/' + job.id + '/approve', 'POST'))}>Approve</button>}
            {['approval', 'queued', 'running'].includes(job.status) && <button disabled={working}
              onClick={() => operate(() => api(local + '/tasks/' + job.id + '/cancel', 'POST'))}>Cancel</button>}
          </td>
        </tr>)}</tbody>
      </table></div>
      {!(workflows ? schedules.length : jobs.length) && <p className="muted">{workflows ? 'No schedules set.' : 'No tasks requested.'}</p>}
    </section>
    {selection && <section className="panel">
      <h2>{label(selection.recipe)} · {selection.status}</h2>
      {selection.events?.length ? <ul>{selection.events.map((event, index) =>
        <li key={index}>{new Date(event.at).toLocaleTimeString()} · {event.event} {event.detail}</li>)}</ul> : null}
      {Object.keys(selection.results).length > 0 && <pre className="tool-output">
        {JSON.stringify(selection.results.report ?? selection.results, null, 2)}</pre>}
    </section>}
  </div>
}
