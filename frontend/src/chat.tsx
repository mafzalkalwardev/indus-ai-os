import {useEffect, useRef, useState, type FormEvent} from 'react'
import {api, check, completion, hasOwnerToken, localFetch, projectUrl, type Conversation, type Message, type Model} from './api'

export function Chat({project, memoryOnly = false}: {project: string; memoryOnly?: boolean}) {
  const conversations = projectUrl(project) + '/conversations'
  const [items, setItems] = useState<Conversation[]>([])
  const [models, setModels] = useState<Model[]>([])
  const [query, setQuery] = useState('')
  const [offset, setOffset] = useState(0)
  const [selection, setSelection] = useState<Conversation | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [pageSize, setPageSize] = useState(0)
  const [draft, setDraft] = useState('')
  const [useContext, setUseContext] = useState(false)
  const [partial, setPartial] = useState('')
  const [pending, setPending] = useState('')
  const [working, setWorking] = useState(false)
  const [error, setError] = useState('')
  const active = useRef<AbortController | null>(null)
  const listRequest = useRef(0)

  async function refresh(search = query, start = offset) {
    const request = ++listRequest.current
    const rows = await api<Conversation[]>(conversations + '?' + new URLSearchParams({
      q: search, offset: String(start),
    }))
    if (request === listRequest.current) {
      setItems(rows)
      setOffset(start)
    }
  }

  useEffect(() => {
    refresh().catch(report)
    api<Model[]>('/api/models').then(setModels).catch(report)
    return () => {
      ++listRequest.current
      active.current?.abort()
    }
  }, [])

  function report(error: unknown) {
    setError(error instanceof Error ? error.message : 'Request failed')
  }

  async function run(operation: () => Promise<void>) {
    setWorking(true)
    setError('')
    try {
      await operation()
    } catch (error) {
      report(error)
    } finally {
      setWorking(false)
    }
  }

  async function open(item: Conversation) {
    const data = await api<Conversation & {messages: Message[]}>(conversations + '/' + item.id)
    setSelection(data)
    setMessages(data.messages)
    setPageSize(data.messages.length)
    setPartial('')
  }

  const path = selection && conversations + '/' + selection.id

  async function save(data: {title: string; model: string | null}) {
    if (!path) return
    setSelection(await api<Conversation>(path, 'PUT', data))
    await refresh()
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (!path || !selection || !draft.trim() || working) return
    const controller = new AbortController()
    const userMessage = draft
    const current = selection
    active.current = controller
    setDraft('')
    setPartial('')
    setPending(userMessage)
    void run(async () => {
      try {
        await completion(path, userMessage, controller.signal, text => setPartial(value => value + text), useContext)
      } catch (error) {
        if (!controller.signal.aborted) report(error)
        else setError('Generation stopped.')
      } finally {
        active.current = null
        setPending('')
        let page = await api<Conversation & {messages: Message[]}>(path)
        const history = [...page.messages]
        while (page.messages.length === 100) {
          page = await api<Conversation & {messages: Message[]}>(path + '?after=' + history.at(-1)?.id)
          history.push(...page.messages)
        }
        setSelection(current)
        setMessages(history)
        setPageSize(page.messages.length)
        setPartial('')
      }
    })
  }

  return <div className="chat-layout">
    <aside className="panel conversations" aria-label="Conversations">
      <button className="primary" disabled={working} onClick={() => run(async () => {
        const item = await api<Conversation>(conversations, 'POST', {title: 'New conversation'})
        setQuery('')
        await refresh('', 0)
        await open(item)
      })}>New conversation</button>
      <form className="search" onSubmit={event => {
        event.preventDefault()
        void run(() => refresh(query, 0))
      }}>
        <input aria-label="Search conversations" placeholder="Search conversations" value={query}
          onChange={event => setQuery(event.target.value)} />
        <button disabled={working}>Search</button>
      </form>
      <div className="conversation-list">
        {items.map(item => <button key={item.id} disabled={working}
          aria-current={selection?.id === item.id ? 'true' : undefined}
          onClick={() => run(() => open(item))}>{item.title}</button>)}
        {!items.length && <p className="muted">No conversations found.</p>}
      </div>
      {(offset > 0 || items.length === 50) && <div className="actions">
        <button disabled={working || offset === 0} onClick={() => run(() => refresh(query, offset - 50))}>Previous</button>
        <button disabled={working || items.length !== 50} onClick={() => run(() => refresh(query, offset + 50))}>Next</button>
      </div>}
    </aside>
    <section className="panel transcript" aria-label="Conversation history">
      {error && <p role="alert" className="error">{error}</p>}
      {!selection ? <p className="muted">Select or create a conversation.</p> : <>
        <form className="actions" key={selection.id} onSubmit={event => {
          event.preventDefault()
          const data = new FormData(event.currentTarget)
          void run(() => save({title: String(data.get('title')), model: String(data.get('model')) || null}))
        }}>
          <input name="title" aria-label="Conversation title" defaultValue={selection.title} maxLength={160} required />
          <select name="model" aria-label="Model" defaultValue={selection.model ?? ''}>
            <option value="">Automatic model</option>
            {selection.model && !models.some(model => model.id === selection.model) &&
              <option value={selection.model}>{selection.model} (unavailable)</option>}
            {models.map(model => <option key={model.id}>{model.id}</option>)}
          </select>
          <button disabled={working}>Save</button>
          {hasOwnerToken() ? <button type="button" disabled={working} onClick={() => run(async () => {
            const response = await localFetch(path + '/export')
            await check(response)
            const download = document.createElement('a')
            download.href = URL.createObjectURL(await response.blob())
            download.download = selection.id + '.json'
            download.click()
            window.setTimeout(() => URL.revokeObjectURL(download.href), 1000)
          })}>Export</button> : <a className="button" href={path + '/export'}>Export</a>}
          <button type="button" disabled={working} onClick={() => {
            if (window.confirm('Delete this conversation and its messages?')) void run(async () => {
              await api(path!, 'DELETE')
              setSelection(null)
              setMessages([])
              await refresh()
            })
          }}>Delete</button>
        </form>
        <div className="messages" aria-live="polite">
          {messages.map(message => <article className={'message ' + message.role} key={message.id}>
            <strong>{message.role === 'user' ? 'You' : 'Assistant'}</strong>
            <p>{message.content}</p>
          </article>)}
          {pageSize === 100 && <button disabled={working} onClick={() => run(async () => {
            const page = await api<{messages: Message[]}>(path + '?after=' + messages.at(-1)?.id)
            setMessages([...messages, ...page.messages])
            setPageSize(page.messages.length)
          })}>Load more messages</button>}
          {pending && <article className="message user"><strong>You</strong><p>{pending}</p></article>}
          {partial && <article className="message assistant"><strong>Assistant</strong><p>{partial}</p></article>}
        </div>
        {!memoryOnly && <form onSubmit={submit} className="composer">
          <textarea aria-label="Message" placeholder="Write a message" rows={3} required
            maxLength={65520} value={draft} onChange={event => setDraft(event.target.value)} />
          <div className="actions">
            <button className="primary" disabled={working || !draft.trim()}>Send</button>
            {hasOwnerToken() && <label><input type="checkbox" checked={useContext}
              onChange={e => setUseContext(e.target.checked)} />Use matching project notes</label>}
            {pending && <button type="button" onClick={() => active.current?.abort()}>Stop</button>}
          </div>
        </form>}
      </>}
    </section>
  </div>
}
