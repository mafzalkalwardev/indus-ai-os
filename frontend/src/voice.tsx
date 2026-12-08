import {useEffect, useRef, useState} from 'react'
import worklet from './pcm-worklet.js?url&no-inline'
import {api, check, localFetch} from './api'

type Capabilities = {transcribe: string[]; synthesize: string[]}
type Entry = {id: number; operation: string; language: string; content: string}
type Capture = {
  stream: MediaStream; context: AudioContext; chunks: Float32Array[];
  samples: number; timer?: number;
}

function closeCapture(capture: Capture) {
  window.clearTimeout(capture.timer)
  capture.stream.getTracks().forEach(track => track.stop())
  void capture.context.close()
}

function encodeWav(chunks: Float32Array[], samples: number) {
  const buffer = new ArrayBuffer(44 + samples * 2)
  const data = new DataView(buffer)
  for (const [offset, text] of [[0, 'RIFF'], [8, 'WAVE'], [12, 'fmt '], [36, 'data']] as const) {
    for (let index = 0; index < text.length; index++) data.setUint8(offset + index, text.charCodeAt(index))
  }
  data.setUint32(4, buffer.byteLength - 8, true)
  data.setUint32(16, 16, true)
  data.setUint16(20, 1, true)
  data.setUint16(22, 1, true)
  data.setUint32(24, 16000, true)
  data.setUint32(28, 32000, true)
  data.setUint16(32, 2, true)
  data.setUint16(34, 16, true)
  data.setUint32(40, samples * 2, true)
  let position = 44
  for (const chunk of chunks) {
    for (const sample of chunk) {
      data.setInt16(position, Math.round(Math.max(-1, Math.min(1, sample)) * 32767), true)
      position += 2
    }
  }
  return buffer
}

export function Voice() {
  const [caps, setCaps] = useState<Capabilities>()
  const [history, setHistory] = useState<Entry[]>([])
  const [recognitionLanguage, setRecognitionLanguage] = useState('')
  const [speechLanguage, setSpeechLanguage] = useState('')
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([])
  const [device, setDevice] = useState('')
  const [recording, setRecording] = useState(false)
  const [working, setWorking] = useState(false)
  const [text, setText] = useState('')
  const [transcript, setTranscript] = useState('')
  const [wakeWord, setWakeWord] = useState('')
  const [file, setFile] = useState<File>()
  const [audio, setAudio] = useState('')
  const [error, setError] = useState('')
  const capture = useRef<Capture>(null)
  const request = useRef<AbortController>(null)
  const mounted = useRef(true)
  const refresh = async () => setHistory(await api<Entry[]>('/api/voice/history'))

  function report(error: unknown) {
    setError(error instanceof Error ? error.message : 'Voice request failed')
  }

  useEffect(() => {
    mounted.current = true
    api<Capabilities>('/api/voice/capabilities').then(data => {
      setCaps(data)
      setRecognitionLanguage(data.transcribe[0] ?? '')
      setSpeechLanguage(data.synthesize[0] ?? '')
    }).catch(report)
    refresh().catch(report)
    navigator.mediaDevices?.enumerateDevices().then(items => {
      setDevices(items.filter(item => item.kind === 'audioinput'))
    }).catch(() => {})
    return () => {
      mounted.current = false
      request.current?.abort()
      if (capture.current) closeCapture(capture.current)
    }
  }, [])
  useEffect(() => () => { if (audio) URL.revokeObjectURL(audio) }, [audio])

  async function voiceRequest(url: string, body: BodyInit, type: string, handle: (res: Response) => Promise<void>) {
    const controller = new AbortController()
    request.current = controller
    setWorking(true)
    setError('')
    try {
      const response = await localFetch(url, {
        method: 'POST', signal: controller.signal, body, headers: {'Content-Type': type},
      })
      await check(response)
      await handle(response)
      await refresh()
    } catch (error) {
      if (!controller.signal.aborted) report(error)
    } finally {
      request.current = null
      setWorking(false)
    }
  }

  async function transcribe(data: BodyInit) {
    const params = new URLSearchParams({language: recognitionLanguage})
    if (wakeWord.trim()) params.set('wake_word', wakeWord.trim())
    setTranscript('')
    await voiceRequest('/api/voice/transcribe?' + params, data, 'audio/wav', async response => {
      const result = await response.json()
      setTranscript(result.text || (result.wake_word_matched === false ? 'Wake word was not recognized.' :
        'No speech was recognized.'))
    })
  }

  function stopCapture(send: boolean) {
    const current = capture.current
    if (!current) return
    capture.current = null
    closeCapture(current)
    setRecording(false)
    if (send && current.samples) void transcribe(encodeWav(current.chunks, current.samples))
  }

  async function startRecording() {
    setWorking(true)
    setError('')
    let stream: MediaStream | undefined
    let context: AudioContext | undefined
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: device ? {deviceId: {exact: device}, channelCount: 1} : {channelCount: 1},
      })
      if (!mounted.current) {
        stream.getTracks().forEach(track => track.stop())
        return
      }
      context = new AudioContext({sampleRate: 16000})
      await context.audioWorklet.addModule(worklet)
      const node = new AudioWorkletNode(context, 'indus-pcm-capture')
      const mute = context.createGain()
      mute.gain.value = 0
      context.createMediaStreamSource(stream).connect(node).connect(mute).connect(context.destination)
      await context.resume()
      if (!mounted.current) {
        closeCapture({stream, context, chunks: [], samples: 0})
        return
      }
      const current: Capture = {stream, context, chunks: [], samples: 0}
      capture.current = current
      current.timer = window.setTimeout(() => stopCapture(true), 25_000)
      node.port.onmessage = ({data}: MessageEvent<Float32Array>) => {
        if (capture.current !== current || current.samples + data.length > 400_000) return
        current.chunks.push(data)
        current.samples += data.length
      }
      setRecording(true)
      void navigator.mediaDevices.enumerateDevices().then(items =>
        setDevices(items.filter(item => item.kind === 'audioinput'))).catch(() => {})
    } catch (error) {
      stream?.getTracks().forEach(track => track.stop())
      if (context) void context.close()
      report(error)
    } finally {
      setWorking(false)
    }
  }

  return <div className="voice-layout">
    {error && <p className="error" role="alert">{error}</p>}
    {caps && !caps.transcribe.length && !caps.synthesize.length &&
      <section className="panel"><p>No local speech provider is available on this host.</p></section>}
    {request.current && <button onClick={() => request.current?.abort()}>Cancel processing</button>}
    {!!caps?.transcribe.length && <section className="panel">
      <h2>Speech recognition</h2>
      <div className="actions">
        <select aria-label="Recognition language" disabled={recording} value={recognitionLanguage}
          onChange={event => setRecognitionLanguage(event.target.value)}>
          {caps.transcribe.map(locale => <option key={locale}>{locale}</option>)}
        </select>
        <select aria-label="Audio device" disabled={recording} value={device} onChange={event => setDevice(event.target.value)}>
          <option value="">Default microphone</option>
          {devices.filter(item => item.deviceId).map((item, index) =>
            <option key={item.deviceId} value={item.deviceId}>{item.label || `Microphone ${index + 1}`}</option>)}
        </select>
        <input aria-label="Required wake word" placeholder="Optional wake word" maxLength={40}
          disabled={recording} value={wakeWord} onChange={event => setWakeWord(event.target.value)} />
      </div>
      <div className="actions">
        {recording ? <>
          <button className="primary" onClick={() => stopCapture(true)}>Stop and transcribe</button>
          <button onClick={() => stopCapture(false)}>Discard recording</button>
        </> : <button className="primary" disabled={working || !navigator.mediaDevices}
          onClick={startRecording}>Start recording</button>}
        <input type="file" accept=".wav,audio/wav" aria-label="WAV file" disabled={recording || working}
          onChange={event => setFile(event.target.files?.[0])} />
        <button disabled={!file || recording || working} onClick={() => file && transcribe(file)}>Transcribe WAV</button>
      </div>
      {transcript && <p role="status">{transcript}</p>}
    </section>}
    {!!caps?.synthesize.length && <form className="panel composer" onSubmit={event => {
      event.preventDefault()
      void voiceRequest('/api/voice/synthesize', JSON.stringify({language: speechLanguage, text}),
        'application/json', async response => setAudio(URL.createObjectURL(await response.blob())))
    }}>
      <h2>Text to speech</h2>
      <select aria-label="Speech language" value={speechLanguage} onChange={event => setSpeechLanguage(event.target.value)}>
        {caps.synthesize.map(locale => <option key={locale}>{locale}</option>)}
      </select>
      <textarea aria-label="Text to synthesize" rows={3} maxLength={500} required
        value={text} onChange={event => setText(event.target.value)} />
      <div className="actions"><button className="primary" disabled={working || recording}>Generate audio</button>
        {audio && <audio controls src={audio} />}</div>
    </form>}
    <section className="panel">
      <h2>Interaction history</h2>
      {!!history.length && <button onClick={async () => {
        if (!window.confirm('Clear saved voice history?')) return
        try { await api('/api/voice/history', 'DELETE'); await refresh() } catch (error) { report(error) }
      }}>Clear history</button>}
      {history.length ? <ul>{history.map(item => <li key={item.id}>{item.language} · {item.operation} · {item.content}</li>)}</ul>
        : <p className="muted">No saved interactions.</p>}
    </section>
  </div>
}
