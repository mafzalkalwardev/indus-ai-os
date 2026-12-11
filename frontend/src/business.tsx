import {useEffect, useState} from 'react'
import {api, projectUrl} from './api'

type Item = {id: string; kind: string; status: string; account: string; payload: object; result: object | null}
type Count = {kind: string; status: string; count: number}

export function Business({project, review}: {project: string; review?: string}) {
  const path = projectUrl(project) + '/business'
  const [rows, setRows] = useState<Item[]>([])
  const [counts, setCounts] = useState<Count[]>([])
  const [selected, setSelected] = useState<Item>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function refresh() {
    const [items, report] = await Promise.all([api<Item[]>(path), api<Count[]>(path + '/report')])
    setRows(items)
    setCounts(report)
  }
  function report(error: unknown) {
    setError(error instanceof Error ? error.message : 'Business action failed')
  }
  useEffect(() => {
    refresh().then(async () => {
      if (review) setSelected(await api<Item>(path + '/' + review))
    }).catch(report)
  }, [])

  async function run(fn: () => Promise<Item>) {
    setBusy(true)
    setError('')
    try { setSelected(await fn()); await refresh() }
    catch (error) { report(error) }
    finally { setBusy(false) }
  }

  return <div className="voice-layout">
    {error && <p className="error" role="alert">{error}</p>}
    <form className="panel composer" onSubmit={event => {
      event.preventDefault()
      const data = new FormData(event.currentTarget)
      void run(() => api<Item>(path, 'POST', {
        key: crypto.randomUUID(), operation: {kind: 'invoice.draft', customer: data.get('customer'),
          currency: data.get('currency'), items: [{description: data.get('description'),
            quantity: Number(data.get('quantity')), unit_minor: Number(data.get('amount'))}]},
      }))
    }}>
      <h2>Invoice draft</h2>
      <input name="customer" aria-label="Customer" placeholder="Customer" maxLength={120} required />
      <div className="actions">
        <input name="currency" aria-label="Currency code" placeholder="USD" pattern="[A-Z]{3}" required />
        <input name="description" aria-label="Line item" placeholder="Line item" maxLength={120} required />
        <label>Quantity <input type="number" name="quantity" min={1} max={10000} defaultValue={1} required /></label>
        <label>Unit price in minor currency units <input type="number" name="amount" min={0} max={100000000} required /></label>
      </div>
      <div className="actions"><button className="primary" disabled={busy}>Request draft</button></div>
    </form>
    <section className="panel">
      <h2>Business proposals</h2>
      <p className="muted">Use the local API documentation to submit proposals for configured external accounts.</p>
      <ul className="workspace-list">{rows.map(row => <li key={row.id}>
        <div><strong>{row.kind}</strong><p>{row.status}</p></div>
        <button disabled={busy} onClick={() => setSelected(row)}>Review</button>
      </li>)}</ul>
      {!rows.length && <p className="muted">No proposals.</p>}
    </section>
    {selected && <section className="panel">
      <h2>{selected.kind} · {selected.status}</h2>
      {selected.account && <p>Account · {selected.account}</p>}
      <pre className="tool-output">{JSON.stringify(selected.result ?? selected.payload, null, 2)}</pre>
      <div className="actions">
        {selected.status === 'proposal' && <button className="primary" disabled={busy}
          onClick={() => run(() => api<Item>(path + '/' + selected.id + '/approve', 'POST'))}>Approve proposal</button>}
        {selected.status === 'approved' && <button className="primary" disabled={busy} onClick={() => {
          if (!selected.account || window.confirm('Execute this action with the selected external account?'))
            void run(() => api<Item>(path + '/' + selected.id + '/execute', 'POST'))
        }}>Execute approved action</button>}
        {['approval', 'proposal', 'approved'].includes(selected.status) &&
          <button disabled={busy} onClick={() => run(() => api<Item>(path + '/' + selected.id + '/cancel', 'POST'))}>Cancel</button>}
      </div>
    </section>}
    <section className="panel">
      <h2>Action report</h2>
      {counts.length ? <ul>{counts.map(row =>
        <li key={row.kind + row.status}>{row.kind} · {row.status} · {row.count}</li>)}</ul>
        : <p className="muted">No recorded actions.</p>}
    </section>
  </div>
}
