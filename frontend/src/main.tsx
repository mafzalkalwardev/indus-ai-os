import {useEffect, useState, type FormEvent} from 'react'
import {createRoot} from 'react-dom/client'
import logo from '../../branding/logo.svg?url'
import '@fontsource/inter/latin-400.css'
import '@fontsource/inter/latin-700.css'
import '@fontsource/jetbrains-mono/latin-400.css'
import {api, check, hasOwnerToken, localFetch, setOwnerToken, type Model} from './api'
import {Approvals} from './approvals'
import {Chat} from './chat'
import {Voice} from './voice'
import {Tools} from './tools'
import {Tasks} from './tasks'
import {Goals} from './goals'
import {Developer} from './developer'
import {ContextNotes} from './context'
import {Knowledge, Projects} from './knowledge'
import {Business} from './business'
import {Studio} from './studio'
import {Maintenance} from './maintenance'
import './style.css'

const groups = [
  ['Overview', 'AI Chat', 'Voice', 'Agents', 'Goals', 'Approvals', 'Projects', 'Developer', 'Workflows', 'Business', 'Terminal'],
  ['Memory', 'Context', 'Knowledge', 'Research', 'Creative Studio', 'Models', 'Plugins', 'Hardware'],
  ['Security', 'Settings', 'Updates and recovery'],
]
const route = (title: string) => title.toLowerCase().replaceAll(' ', '-')
const pages = groups.flat()

type Hardware = {
  profile: {
    os: string; arch: string; logical_cpus?: number; total_ram_bytes: number | null;
    available_ram_bytes: number | null; storage_free_bytes: number | null;
    gpus: {name: string; shared_gpu: boolean | null; dedicated_vram_bytes: number | null}[] | null;
  };
  budget: {ram_bytes: number | null; max_parallel: number};
}

const gib = (bytes: number | null) => bytes === null ? 'Unknown' : `${(bytes / 1024 ** 3).toFixed(2)} GiB`

function HardwareView({overview = false}: {overview?: boolean}) {
  const [report, setReport] = useState<Hardware>()
  const [error, setError] = useState('')
  async function refresh() {
    setError('')
    try {
      setReport(await api('/api/hardware'))
    } catch {
      setReport(undefined)
      setError('Could not read hardware from the local runtime.')
    }
  }
  useEffect(() => { void refresh() }, [])
  const hardware = report?.profile
  return <section aria-label="Hardware report">
    <div className="section-heading"><h2>{overview ? 'Host resources' : 'System profile'}</h2>
      <button onClick={refresh}>Refresh</button></div>
    {error ? <p className="error" role="alert">{error}</p> : !hardware || !report ?
      <p role="status">Reading host resources…</p> : <>
        <dl className="metrics">
          <div className="panel"><dt>Available RAM</dt><dd>{gib(hardware.available_ram_bytes)}</dd>
            <small>{gib(hardware.total_ram_bytes)} installed</small></div>
          <div className="panel"><dt>Inference budget</dt><dd>{gib(report.budget.ram_bytes)}</dd>
            <small>{report.budget.max_parallel} concurrent inference slots</small></div>
          <div className="panel"><dt>Free storage</dt><dd>{gib(hardware.storage_free_bytes)}</dd>
            <small>Runtime data volume</small></div>
          <div className="panel"><dt>Operating system</dt><dd>{hardware.os}</dd>
            <small>{hardware.arch}</small></div>
        </dl>
        {!overview && <div className="panel"><h2>Graphics adapters</h2>
          {hardware.gpus?.length ? <ul>{hardware.gpus.map((gpu, index) => <li key={index}>
            {gpu.name} · {gpu.shared_gpu === true ? 'Shared memory' : gib(gpu.dedicated_vram_bytes)}
          </li>)}</ul> : <p className="muted">No graphics adapter information reported.</p>}
        </div>}
      </>}
  </section>
}

function Models() {
  const [models, setModels] = useState<Model[]>()
  const [error, setError] = useState('')
  const [health, setHealth] = useState<Record<string, string>>({})
  const [runtime, setRuntime] = useState<{model: string | null; verified: boolean}>()
  const [runtimeError, setRuntimeError] = useState('')
  const [busy, setBusy] = useState(false)
  const [transfer, setTransfer] = useState<{
    state: string; model?: string; received?: number; total?: number; error?: string
  }>()
  const [importError, setImportError] = useState('')
  const [imported, setImported] = useState('')
  const [importBusy, setImportBusy] = useState(false)
  const transferring = ['starting', 'downloading', 'verifying'].includes(transfer?.state ?? '')
  const refresh = () => api<{model: string | null; verified: boolean}>('/api/model-runtime')
  useEffect(() => {
    let active = true
    const timer = window.setInterval(poll, 5000)
    function poll() {
      refresh().then(value => { if (active) setRuntime(value) })
        .catch(() => { if (active) setRuntime(undefined) })
      api<NonNullable<typeof transfer>>('/api/model-transfers').then(value => { if (active) setTransfer(value) })
        .catch(() => { if (active) setTransfer(undefined) })
    }
    poll()
    return () => { active = false; window.clearInterval(timer) }
  }, [])
  async function control(action: 'start' | 'stop' | 'switch', model?: string) {
    setBusy(true)
    setRuntimeError('')
    try {
      setRuntime(await api('/api/model-runtime/' + action, 'POST', action === 'stop' ? undefined : {model}))
    } catch (error) {
      setRuntimeError(error instanceof Error ? error.message : 'Managed model operation failed')
    } finally { setBusy(false) }
  }
  useEffect(() => { api<Model[]>('/api/models').then(setModels).catch(error => setError(error.message)) },
    [transfer?.state === 'completed'])
  async function download(action: 'start' | 'cancel', model?: string) {
    setBusy(true)
    setRuntimeError('')
    try {
      setTransfer(await api('/api/model-transfers/' + action, 'POST', model ? {model} : undefined))
    } catch (error) { setRuntimeError(error instanceof Error ? error.message : 'Model download failed') }
    finally { setBusy(false) }
  }
  async function importModel(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const values = new FormData(form)
    const artifact = values.get('artifact')
    if (!(artifact instanceof File) || !artifact.size) {
      setImportError('Choose a local GGUF file.')
      return
    }
    setImportBusy(true)
    setImportError('')
    setImported('')
    try {
      const response = await localFetch('/api/models/import', {method: 'POST', body: artifact, headers: {
        'Content-Type': 'application/octet-stream',
        'X-Indus-Model-Id': String(values.get('id') ?? ''),
        'X-Indus-Model-License': String(values.get('license') ?? ''),
        'X-Indus-Model-Provenance': String(values.get('provenance') ?? ''),
        'X-Indus-Model-Context': String(values.get('context') ?? ''),
        'X-Indus-Model-Kv-Bytes': String(values.get('kvBytes') ?? ''),
        'X-Indus-Model-Template': String(values.get('template') ?? 'plain'),
      }})
      await check(response)
      const result = await response.json() as {id: string; sha256: string; bytes: number}
      setImported(`${result.id} registered · ${(result.bytes / 1024 ** 2).toFixed(1)} MiB · SHA-256 ${result.sha256}`)
      setModels(await api<Model[]>('/api/models'))
      form.reset()
    } catch (error) { setImportError(error instanceof Error ? error.message : 'Model import failed') }
    finally { setImportBusy(false) }
  }
  if (error) return <p role="alert" className="error">{error}</p>
  if (!models) return <p role="status">Reading configured models…</p>
  return <section className="panel">
    {runtimeError && <p className="error" role="alert">{runtimeError}</p>}
    {transfer?.model && <p role="status">
      {transfer.model} · {transfer.state}
      {transfer.received !== undefined && transfer.total !== undefined &&
        ` · ${transfer.received.toLocaleString()} / ${transfer.total.toLocaleString()} bytes`}
      {transfer.error && ` · ${transfer.error}`}
    </p>}
    {transferring && <button disabled={busy} onClick={() => download('cancel')}>Cancel download</button>}
    {runtime?.model && <p role="status">{runtime.model} · {runtime.verified ? 'Verified backend' : 'Backend unavailable'}</p>}
    {hasOwnerToken() && <details className="panel">
      <summary>Register a local GGUF model</summary>
      <p className="muted">The selected file is copied into portable model storage. INDUS verifies the GGUF structure and records its checksum, license, and source. Keep at least 10 GiB free.</p>
      {importError && <p className="error" role="alert">{importError}</p>}
      {imported && <p role="status">{imported}</p>}
      <form onSubmit={event => void importModel(event)} className="settings">
        <label>Model ID<input name="id" required pattern="[A-Za-z0-9._-]{1,128}" maxLength={128} /></label>
        <label>GGUF file<input name="artifact" type="file" accept=".gguf,application/octet-stream" required /></label>
        <label>License<input name="license" required maxLength={100} /></label>
        <label>Source or provenance<input name="provenance" required maxLength={2048} /></label>
        <label>Context tokens<input name="context" type="number" min={2} max={1048576} defaultValue={512} required /></label>
        <label>KV cache bytes per token<input name="kvBytes" type="number" min={1} defaultValue={256} required /></label>
        <label>Chat template<select name="template" defaultValue="plain"><option value="plain">Plain text</option><option value="qwen2.5">Qwen 2.5 / ChatML</option><option value="llama2">Llama 2 chat</option><option value="llama3">Llama 3 instruct</option></select></label>
        <button className="primary" disabled={importBusy}>{importBusy ? 'Verifying and registering…' : 'Import model'}</button>
      </form>
    </details>}
    {runtime?.model && <button disabled={busy} onClick={() => control('stop')}>Stop managed model</button>}
    {!runtime?.model && hasOwnerToken() && models.some(model => model.suggested) &&
      <button disabled={busy} onClick={() => control('start')}>Start recommended model</button>}
    {models.length ? <div className="table-scroll"><table>
      <thead><tr><th>Model</th><th>Context tokens</th><th>Memory fit</th><th>Backend</th></tr></thead>
      <tbody>{models.map(model => <tr key={model.id}><th scope="row">{model.id}</th>
        <td>{model.context_tokens.toLocaleString()}</td>
        <td>{model.estimated_ram === null ? 'Artifact unavailable' :
          `${gib(model.estimated_ram)} required / ${gib(model.available_budget)} available. ${model.suggested
            ? 'Suggested by RAM' : model.fits ? 'Fits measured budget' : 'Insufficient measured RAM'}`}
          {model.license && <p className="muted">{model.license}</p>}</td>
        <td>{model.chat_template !== 'plain' && runtime?.model !== model.id && <button disabled={busy}
          onClick={() => control(runtime?.model ? 'switch' : 'start', model.id)}>
          {runtime?.model ? 'Switch managed model' : 'Start managed model'}
        </button>}
          {hasOwnerToken() && model.download_enabled && model.estimated_ram === null &&
            <button disabled={busy || transferring} onClick={() => download('start', model.id)}>
              Approve download{model.download_bytes ? ` · ${(model.download_bytes / 1024 ** 2).toFixed(1)} MiB` : ''}
            </button>}
          <button onClick={() => {
          setHealth(value => ({...value, [model.id]: 'Checking…'}))
          api<{verified: boolean}>('/api/models/' + encodeURIComponent(model.id) + '/health')
            .then(result => setHealth(value => ({...value, [model.id]: result.verified ? 'Verified identity' : 'Unavailable or unverified'})))
            .catch(() => setHealth(value => ({...value, [model.id]: 'Health check failed'})))
        }}>Check health</button><p role="status">{health[model.id]}</p></td></tr>)}</tbody>
    </table></div> : <p>No models configured. Add an approved local model to <code>config/models.json</code>.</p>}
  </section>
}

function VaultControls() {
  const [vault, setVault] = useState<{configured: boolean; unlocked: boolean}>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const refresh = () => api<{configured: boolean; unlocked: boolean}>('/api/security/vault').then(setVault)
  useEffect(() => { refresh().catch(error => setError(error.message)) }, [])
  return <section className="panel">
    <h2>Credential vault</h2>
    {error && <p className="error" role="alert">{error}</p>}
    {vault && <p role="status">{!vault.configured ? 'No vault configured' : vault.unlocked ? 'Unlocked' :
      'Locked. Restart from a terminal to unlock.'}</p>}
    {!vault && !error && <p role="status">Checking vault status…</p>}
    {vault?.unlocked && <button disabled={busy} onClick={async () => {
      setError('')
      setBusy(true)
      try {
        await api('/api/security/vault/lock', 'POST')
        await refresh()
      } catch (error) { setError(error instanceof Error ? error.message : 'Unable to lock the vault') }
      finally { setBusy(false) }
    }}>Lock vault</button>}
  </section>
}

function Runtime({security}: {security: boolean}) {
  const [runtime, setRuntime] = useState<Record<string, string | number | boolean>>()
  const [error, setError] = useState('')
  useEffect(() => {
    api<Record<string, string | number | boolean>>('/api/runtime').then(setRuntime)
      .catch(error => setError(error.message))
  }, [])
  if (error) return <p role="alert" className="error">{error}</p>
  if (!runtime) return <p role="status">Reading runtime settings…</p>
  const fields = security ? [
    ['Network tools', 'network_tools_enabled'], ['External publication', 'external_publish_enabled'],
    ['Automatic update activation', 'self_update_auto_activate'], ['Microphone default', 'voice_microphone_default'],
  ] : [['Bind address', 'bind'], ['Port', 'port'], ['Conversation storage', 'memory']]
  return <><section className="panel">
    <dl className="settings">{fields.map(([label, key]) =>
      <div key={key}><dt>{label}</dt><dd>{typeof runtime[key] === 'boolean'
        ? runtime[key] ? 'Enabled in configuration' : 'Disabled in configuration' : runtime[key]}</dd></div>)}</dl>
    <p className="muted">{security ? hasOwnerToken() ? 'Owner sign-in protects the local API.' :
      'Owner access is unconfigured. Restart from a local terminal with indus serve --owner-setup to set it up.' :
      'Edit config/runtime-defaults.json in the portable home and restart to change these values.'}</p>
  </section>{security && hasOwnerToken() && <VaultControls />}</>
}

function Overview() {
  const [status, setStatus] = useState('Checking local connection…')
  useEffect(() => {
    api<{status: string}>('/health').then(result => setStatus(result.status === 'ok' ?
      'Local runtime online' : 'Unexpected runtime health response'))
      .catch(() => setStatus('Local runtime unavailable'))
  }, [])
  return <>
    <section className="hero panel">
      <div><p role="status" className="runtime-status">{status}</p>
        <h2>Your Intelligence.<br />Your Infrastructure.</h2>
        <div className="actions"><a className="button primary" href="#ai-chat">Open AI Chat</a>
          <a className="button" href="#models">View models</a></div>
      </div>
      <img src={logo} alt="" width="228" height="228" />
    </section>
    <HardwareView overview />
  </>
}

function App() {
  const [hash, setHash] = useState(() => location.hash.slice(1))
  const [pageRoute, query] = hash.split('?', 2)
  const page = pages.find(item => route(item) === pageRoute) ?? 'Overview'
  const params = new URLSearchParams(query)
  const requested = params.get('review') ?? ''
  const review = /^[a-f0-9]{32}$/.test(requested) ? requested : undefined
  const workspace = params.get('workspace') ?? ''
  const patchReview = review && /^[a-f0-9]{32}$/.test(workspace) ? {workspace, proposal: review} : undefined
  const [project, setProject] = useState(() => {
    const stored = localStorage.getItem('indus-project') ?? 'local'
    return /^[A-Za-z0-9_-]{1,80}$/.test(stored) ? stored : 'local'
  })
  function selectProject(id: string) {
    setProject(id)
    localStorage.setItem('indus-project', id)
  }
  useEffect(() => {
    const onHash = () => setHash(location.hash.slice(1))
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])
  return <div className="layout">
    <a href="#main-content" className="skip-link" onClick={event => {
      event.preventDefault()
      document.getElementById('main-content')?.focus()
    }}>Skip to content</a>
    <aside className="sidebar">
      <a href="#overview" className="brand"><img src={logo} alt="" width="44" height="44" />
        <span>INDUS <b>AI OS</b></span></a>
      <nav aria-label="Workspace">
        {groups.map(group => <ul key={group[0]}>{group.map(item => <li key={item}>
          <a href={'#' + route(item)} aria-current={page === item ? 'page' : undefined}>{item}</a>
        </li>)}</ul>)}
      </nav>
    </aside>
    <main id="main-content" tabIndex={-1}>
      <header className="page-header"><h1>{page}</h1>
        {['AI Chat', 'Agents', 'Goals', 'Approvals', 'Developer', 'Workflows', 'Business', 'Terminal', 'Memory', 'Context', 'Knowledge', 'Research'].includes(page) &&
          <a href="#projects" className="muted">Workspace · {project}</a>}</header>
      {page === 'Overview' && <Overview />}
      {page === 'AI Chat' && <Chat project={project} key={'chat-' + project} />}
      {page === 'Projects' && <Projects active={project} select={selectProject} />}
      {page === 'Voice' && <Voice />}
      {page === 'Terminal' && <Tools project={project} key={project} />}
      {page === 'Agents' && <Tasks project={project} key={'agents-' + project + review} workflows={false} review={review} />}
      {page === 'Goals' && <Goals project={project} key={'goals-' + project + review} review={review} />}
      {page === 'Approvals' && <Approvals project={project} key={project} />}
      {page === 'Developer' && <Developer project={project} key={`developer-${project}-${workspace}-${review}`} review={patchReview} />}
      {page === 'Workflows' && <Tasks project={project} key={'workflows-' + project} workflows />}
      {page === 'Business' && <Business project={project} key={project + review} review={review} />}
      {page === 'Memory' && <Chat project={project} key={'memory-' + project} memoryOnly />}
      {page === 'Context' && <ContextNotes project={project} key={'context-' + project} />}
      {page === 'Knowledge' && <Knowledge project={project} key={'knowledge-' + project} />}
      {page === 'Research' && <Knowledge project={project} key={'research-' + project} research />}
      {page === 'Creative Studio' && <Studio />}
      {page === 'Plugins' && <Maintenance key="plugins" plugins />}
      {page === 'Updates and recovery' && <Maintenance key="recovery" plugins={false} />}
      {page === 'Hardware' && <HardwareView />}
      {page === 'Models' && <Models />}
      {page === 'Settings' && <Runtime security={false} />}
      {page === 'Security' && <Runtime security />}
    </main>
  </div>
}
function OwnerBoundary() {
  const [state, setState] = useState<'loading' | 'open' | 'setup' | 'setup-expired' | 'locked' | 'authenticated' | 'failed'>('loading')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    api<{required: boolean; setup?: 'ready' | 'expired'}>('/api/auth/status').then(result =>
      setState(result.setup === 'ready' ? 'setup' : result.setup === 'expired' ? 'setup-expired' :
        result.required ? 'locked' : 'open'))
      .catch(() => setState('failed'))
    const onEnd = () => setState('locked')
    window.addEventListener('indus-session-ended', onEnd)
    return () => window.removeEventListener('indus-session-ended', onEnd)
  }, [])
  if (state === 'loading' || state === 'failed') return <main>
    <p role="status">{state === 'loading' ? 'Checking owner access…' : 'Owner access is unavailable. Reload to retry.'}</p>
  </main>
  if (state === 'open') return <App />
  if (state === 'setup-expired') return <main>
    <p role="status">Owner setup expired. Restart in owner setup mode for a new code.</p>
  </main>
  if (state === 'setup') return <main><form className="panel composer" onSubmit={async event => {
    event.preventDefault()
    const form = event.currentTarget
    const fields = new FormData(form)
    setError('')
    setBusy(true)
    try {
      await api('/api/auth/setup', 'POST', {
        token: fields.get('token'), password: fields.get('password'), confirmation: fields.get('confirmation'),
      })
      form.reset()
      setState('locked')
    } catch (error) {
      setError(error instanceof Error ? error.message : 'Owner setup failed')
    } finally { setBusy(false) }
  }}>
    <h1>Set up owner access</h1>
    <p>Enter the one-time code from the local terminal and choose an owner passphrase.</p>
    <label>Setup code <input name="token" type="password" autoComplete="off" minLength={43} maxLength={43} required /></label>
    <label>New owner passphrase <input name="password" type="password" autoComplete="new-password"
      minLength={12} maxLength={128} required /></label>
    <label>Confirm owner passphrase <input name="confirmation" type="password" autoComplete="new-password"
      minLength={12} maxLength={128} required /></label>
    {error && <p role="alert" className="error">{error}</p>}
    <div className="actions"><button className="primary" disabled={busy}>Create owner access</button></div>
  </form></main>
  if (state === 'authenticated') return <>
    <button className="sign-out" onClick={async () => {
      try { await api('/api/auth/logout', 'POST') }
      finally { setOwnerToken(''); setState('locked') }
    }}>Sign out</button>
    <App />
  </>
  return <main><form className="panel composer" onSubmit={async event => {
    event.preventDefault()
    const form = event.currentTarget
    const password = String(new FormData(form).get('password'))
    form.reset()
    setError('')
    setBusy(true)
    try {
      const result = await api<{token: string}>('/api/auth/login', 'POST', {password})
      setOwnerToken(result.token)
      setState('authenticated')
    } catch (error) {
      setError(error instanceof Error ? error.message : 'Sign-in failed')
    } finally { setBusy(false) }
  }}>
    <h1>INDUS AI OS</h1>
    <label>Owner passphrase <input name="password" type="password" autoComplete="current-password"
      minLength={12} maxLength={128} required /></label>
    {error && <p role="alert" className="error">{error}</p>}
    <div className="actions"><button className="primary" disabled={busy}>Sign in</button></div>
  </form></main>
}

createRoot(document.getElementById('root')!).render(<OwnerBoundary />)
