export type Conversation = {id: string; title: string; model: string | null; created_at: string}
export type Message = {id: number; role: 'user' | 'assistant'; content: string}
export type Model = {
  id: string; context_tokens: number; estimated_ram: number | null; available_budget: number | null;
  fits: boolean; suggested: boolean; license: string | null; chat_template: string
  download_bytes?: number | null; download_enabled?: boolean
}
export const projectUrl = (project: string) => '/api/projects/' + encodeURIComponent(project)

let ownerToken = ''
export function setOwnerToken(token: string) { ownerToken = token }
export function hasOwnerToken() { return !!ownerToken }

export async function localFetch(url: string, options: RequestInit = {}) {
  const target = new URL(url, window.location.origin)
  if (target.origin !== window.location.origin) throw new Error('Expected a local API URL')
  const headers = new Headers(options.headers)
  const session = ownerToken
  if (session) headers.set('Authorization', 'Bearer ' + session)
  const response = await fetch(target, {...options, headers, redirect: 'error'})
  if (response.status === 401 && session && ownerToken === session) {
    ownerToken = ''
    window.dispatchEvent(new Event('indus-session-ended'))
  }
  return response
}

export async function check(response: Response) {
  if (response.ok) return
  const body = await response.json().catch(() => null)
  throw new Error(typeof body?.detail === 'string' ? body.detail : `Request failed (${response.status})`)
}

export async function api<T>(url: string, method = 'GET', data?: object): Promise<T> {
  const response = await localFetch(url, {
    method,
    ...(data && {headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)}),
  })
  await check(response)
  return response.status === 204 ? undefined as T : response.json()
}

export async function completion(
  url: string, message: string, signal: AbortSignal, onDelta: (text: string) => void, useContext = false,
) {
  const response = await localFetch(url + '/stream', {
    method: 'POST', signal, headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({message, use_context: useContext}),
  })
  await check(response)
  if (!response.body) throw new Error('Streaming response unavailable')
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let pending = ''
  try {
    for (;;) {
      const {value, done} = await reader.read()
      if (done) throw new Error('Connection closed before completion')
      pending += value
      let boundary = pending.indexOf('\n\n')
      while (boundary >= 0) {
        const frame = pending.slice(0, boundary)
        pending = pending.slice(boundary + 2)
        const [event, data] = frame.split('\n')
        const payload = JSON.parse(data.slice(6))
        if (event === 'event: delta') onDelta(payload.text)
        if (event === 'event: error') throw new Error(payload.detail)
        if (event === 'event: done') return
        boundary = pending.indexOf('\n\n')
      }
    }
  } finally {
    await reader.cancel().catch(() => {})
  }
}
