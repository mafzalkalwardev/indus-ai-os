import {useEffect, useState} from 'react'
import {api, check, localFetch} from './api'

type Capabilities = {transforms: string[]; document_text: boolean; ocr: boolean; vision: boolean; generation: boolean}
type Output = {url: string; type: string}
const operations: Record<string, string> = {
  thumbnail: 'Create thumbnail', audio: 'Extract or convert audio', clip: 'Create short video clip',
  document: 'Extract document text', ocr: 'Read text in an image', describe: 'Describe image', generate: 'Generate image',
}
const formats: Record<string, string> = {
  png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', wav: 'audio/wav', mp4: 'video/mp4',
  txt: 'text/plain', md: 'text/markdown',
  docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
}
const suffixes: Record<string, string> = {'image/png': '.png', 'audio/wav': '.wav', 'video/mp4': '.mp4'}

export function Studio() {
  const [available, setAvailable] = useState<string[]>()
  const [action, setAction] = useState('document')
  const [file, setFile] = useState<File>()
  const [prompt, setPrompt] = useState('')
  const [text, setText] = useState('')
  const [output, setOutput] = useState<Output>()
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')

  function report(error: unknown) {
    setError(error instanceof Error ? error.message : 'Media processing failed')
  }
  useEffect(() => {
    api<Capabilities>('/api/media/capabilities').then(result => setAvailable([
      'document', ...result.transforms, ...(result.ocr ? ['ocr'] : []),
      ...(result.vision ? ['describe'] : []), ...(result.generation ? ['generate'] : []),
    ])).catch(report)
  }, [])
  useEffect(() => () => { if (output) URL.revokeObjectURL(output.url) }, [output])

  async function process() {
    setPending(true)
    setError('')
    setText('')
    setOutput(undefined)
    try {
      const kind = file && formats[file.name.split('.').at(-1)?.toLowerCase() ?? '']
      if (action !== 'generate' && (!file || !kind || file.size > 8 * 1024 ** 2)) {
        throw new Error('Choose a supported input file up to 8 MiB.')
      }
      const response = action === 'generate' ? await localFetch('/api/media/generate', {
        method: 'POST', body: JSON.stringify({prompt}), headers: {'Content-Type': 'application/json'},
      }) : await localFetch('/api/media/transform/' + action + (action === 'describe' && prompt.trim()
        ? '?' + new URLSearchParams({prompt}) : ''), {
        method: 'POST', body: file, headers: {'Content-Type': kind!},
      })
      await check(response)
      if (response.headers.get('content-type')?.startsWith('application/json')) {
        setText((await response.json()).text || 'No text was found.')
      } else {
        const blob = await response.blob()
        setOutput({url: URL.createObjectURL(blob), type: blob.type})
      }
    } catch (error) { report(error) }
    finally { setPending(false) }
  }

  return <div className="voice-layout">
    {error && <p className="error" role="alert">{error}</p>}
    <form className="panel composer" onSubmit={event => { event.preventDefault(); void process() }}>
      <select aria-label="Creative operation" value={action} onChange={event => setAction(event.target.value)}>
        {available?.map(key => <option value={key} key={key}>{operations[key]}</option>)}
      </select>
      {action !== 'generate' && <input type="file" aria-label="Media or document" required
        accept=".png,.jpg,.jpeg,.wav,.mp4,.txt,.md,.docx" onChange={event => setFile(event.target.files?.[0])} />}
      {['generate', 'describe'].includes(action) && <textarea aria-label="Prompt" rows={3}
        maxLength={4000} required={action === 'generate'} value={prompt} onChange={event => setPrompt(event.target.value)} />}
      <div className="actions"><button className="primary" disabled={pending || !available}>Process locally</button></div>
    </form>
    {(output || text) && <section className="panel">
      <h2>Output</h2>
      {text && <pre className="tool-output">{text}</pre>}
      {output && <>
        {output.type === 'image/png' && <img src={output.url} className="tool-capture" alt="Processed media" />}
        {output.type === 'audio/wav' && <audio controls src={output.url} />}
        {output.type === 'video/mp4' && <video controls className="tool-capture" src={output.url} />}
        <div className="actions"><a className="button" href={output.url}
          download={'indus-output' + (suffixes[output.type] ?? '')}>Download</a></div>
      </>}
    </section>}
  </div>
}
