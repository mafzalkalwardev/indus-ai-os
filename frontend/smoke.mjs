import assert from 'node:assert/strict'
import {spawn, spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp, mkdir, rm, writeFile} from 'node:fs/promises'
import {createServer} from 'node:net'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {setTimeout as sleep} from 'node:timers/promises'
import {chromium} from 'playwright-core'

const socket = createServer()
socket.listen(0, '127.0.0.1')
await once(socket, 'listening')
const {port} = socket.address()
socket.close()
await once(socket, 'close')
const home = await mkdtemp(join(tmpdir(), 'indus dashboard '))
const config = join(home, 'config')
const base = `http://127.0.0.1:${port}`
const python = process.env.INDUS_SMOKE_PYTHON || (process.platform === 'win32'
  ? '../.venv/Scripts/python.exe' : '../.venv/bin/python')
const setupSmoke = process.env.INDUS_TEST_OWNER_SETUP === '1'
const authSmoke = setupSmoke || process.env.INDUS_TEST_OWNER_AUTH === '1'
const fixturePassword = 'Disposable smoke passphrase'
const fixtureSetupCode = 'A'.repeat(43)
let backend, exited, browser
try {
  await mkdir(config)
  await writeFile(join(config, 'runtime-defaults.json'), JSON.stringify({port}))
  if (authSmoke) {
    await writeFile(join(config, 'tool-policy.json'), JSON.stringify({
      enabled: true, projects: {local: ['files.write']},
    }))
  }
  if (authSmoke && !setupSmoke) {
    const prepared = spawnSync(python, ['-c',
      'from pathlib import Path; import sys; from unittest.mock import patch; from indus.owner_access import configure_owner; p=sys.stdin.read(); pctx=patch("getpass.getpass", return_value=p); pctx.start(); configure_owner(Path(sys.argv[1])/"runtime-data")',
      home], {input: fixturePassword, encoding: 'utf-8'})
    assert.equal(prepared.status, 0, prepared.stderr)
  }
  const startup = setupSmoke ? ['-c',
    'import hashlib, sys, uvicorn; from pathlib import Path; from indus.main import create_app; uvicorn.run(create_app(Path(sys.argv[1]), owner_setup_digest=hashlib.sha256(sys.argv[3].encode()).digest()), host="127.0.0.1", port=int(sys.argv[2]), access_log=False)',
    home, String(port), fixtureSetupCode,
  ] : [
    '-c', 'from indus.main import main; main()', '--home', home,
  ]
  backend = spawn(python, startup, {stdio: 'inherit'})
  exited = new Promise(resolve => {
    backend.once('exit', resolve)
    backend.once('error', error => { console.error(error); resolve(null) })
  })
  let healthy = false
  for (let attempt = 0; attempt < 80; attempt++) {
    const response = await fetch(base + '/health').catch(() => null)
    if (response?.ok) {
      healthy = true
      break
    }
    await sleep(125)
  }
  assert(healthy, 'Backend did not start')
  const nativeSpeech = !authSmoke && process.env.INDUS_TEST_NATIVE_SPEECH === '1'
  const browserArgs = []
  if (nativeSpeech) {
    const response = await fetch(base + '/api/voice/synthesize', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({text: 'Hello world', language: 'en-US'}),
    })
    assert(response.ok, await response.clone().text())
    const fixture = join(home, 'native-speech.wav')
    const waveform = Buffer.from(await response.arrayBuffer())
    const padded = Buffer.concat([waveform.subarray(0, 44), Buffer.alloc(32_000), waveform.subarray(44)])
    padded.writeUInt32LE(padded.length - 8, 4)
    padded.writeUInt32LE(padded.length - 44, 40)
    await writeFile(fixture, padded)
    browserArgs.push('--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream',
      '--use-file-for-fake-audio-capture=' + fixture)
  }
  browser = await chromium.launch({
    ...(process.env.INDUS_SMOKE_BROWSER
      ? {executablePath: process.env.INDUS_SMOKE_BROWSER} : {channel: 'msedge'}),
    args: browserArgs,
  })
  const page = await browser.newPage({viewport: {width: 1150, height: 850}})
  if (nativeSpeech) await page.context().grantPermissions(['microphone'], {origin: base})
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  await page.goto(base)
  const signIn = async () => {
    await page.getByLabel('Owner passphrase', {exact: true}).fill(fixturePassword)
    await page.getByRole('button', {name: 'Sign in', exact: true}).click()
    await page.getByRole('button', {name: 'Sign out', exact: true}).waitFor()
  }
  if (authSmoke) {
    assert.equal((await fetch(base + '/api/projects')).status, 401)
    if (setupSmoke) {
      await page.getByLabel('Setup code').fill(fixtureSetupCode)
      await page.getByLabel('New owner passphrase').fill(fixturePassword)
      await page.getByLabel('Confirm owner passphrase').fill(fixturePassword)
      await page.getByRole('button', {name: 'Create owner access'}).click()
    }
    await signIn()
  }
  await page.getByRole('heading', {name: 'Overview', exact: true, level: 1}).waitFor()
  await page.keyboard.press('Tab')
  if (authSmoke) await page.keyboard.press('Tab')
  assert.equal(await page.evaluate(() => document.activeElement?.textContent), 'Skip to content')
  await page.keyboard.press('Enter')
  assert.equal(await page.evaluate(() => document.activeElement?.id), 'main-content')
  await page.getByText('Local runtime online').waitFor()
  await page.getByText('Available RAM').waitFor()
  assert(await page.locator('.hero img').evaluate(img => img.complete && img.naturalWidth > 0))
  await page.getByRole('link', {name: 'Models', exact: true}).click()
  await page.getByText('No models configured', {exact: false}).waitFor()
  await page.getByRole('link', {name: 'AI Chat', exact: true}).click()
  await page.getByRole('button', {name: 'New conversation'}).click()
  await page.getByRole('textbox', {name: 'Conversation title'}).fill('Dashboard smoke')
  await page.getByRole('button', {name: 'Save', exact: true}).click()
  await page.getByRole('button', {name: 'Dashboard smoke'}).waitFor()
  await page.getByRole('textbox', {name: 'Message', exact: true}).fill('Local persistence test')
  await page.getByRole('button', {name: 'Send', exact: true}).click()
  await page.getByRole('alert').waitFor()
  await page.getByText('Local persistence test', {exact: true}).waitFor()
  await page.reload()
  if (authSmoke) await signIn()
  await page.getByRole('button', {name: 'Dashboard smoke'}).click()
  await page.getByText('Local persistence test', {exact: true}).waitFor()
  const [download] = await Promise.all([
    page.waitForEvent('download'), page.getByRole(authSmoke ? 'button' : 'link', {name: 'Export'}).click(),
  ])
  assert.match(download.suggestedFilename(), /^[0-9a-f]{32}\.json$/)
  await page.setViewportSize({width: 390, height: 800})
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth))
  for (const name of ['Voice', 'Agents', 'Projects', 'Workflows', 'Terminal', 'Memory',
    'Business', 'Knowledge', 'Research', 'Creative Studio', 'Plugins', 'Hardware', 'Security', 'Settings', 'Updates and recovery']) {
    await page.getByRole('link', {name, exact: true}).click()
    await page.getByRole('heading', {name, exact: true, level: 1}).waitFor()
  }
  await page.getByText('Encrypted SQLite recovery', {exact: true}).click()
  await page.getByText(/restore-encrypted --backup-from/).waitFor()
  await page.getByRole('link', {name: 'Knowledge', exact: true}).click()
  await page.getByRole('textbox', {name: 'Document title'}).fill('Smoke reference')
  await page.getByRole('textbox', {name: 'Document text'}).fill('Local reference includes tide measurements.')
  await page.getByRole('button', {name: 'Index document'}).click()
  await page.getByText('Smoke reference', {exact: true}).waitFor()
  await page.getByRole('link', {name: 'Research', exact: true}).click()
  await page.getByRole('heading', {name: 'Research', exact: true, level: 1}).waitFor()
  await page.getByRole('textbox', {name: 'Document query'}).fill('tide')
  await page.getByRole('button', {name: 'Find citations'}).click()
  await page.getByText('[1] Smoke reference').waitFor()
  await page.getByRole('link', {name: 'Creative Studio', exact: true}).click()
  await page.getByRole('heading', {name: 'Creative Studio', exact: true, level: 1}).waitFor()
  await page.getByLabel('Media or document').setInputFiles({
    name: 'fixture.txt', mimeType: 'text/plain', buffer: Buffer.from('Studio smoke extracted this text.'),
  })
  await page.getByRole('button', {name: 'Process locally'}).click()
  await page.getByText('Studio smoke extracted this text.', {exact: true}).waitFor()
  if (authSmoke) {
    await page.getByRole('link', {name: 'Security', exact: true}).click()
    await page.getByRole('heading', {name: 'Credential vault', exact: true}).waitFor()
    await page.getByText('No vault configured', {exact: true}).waitFor()
    await page.getByRole('link', {name: 'Terminal', exact: true}).click()
    await page.getByLabel('Operation').selectOption('files.write')
    await page.getByLabel('Workspace path').fill('tool-smoke.txt')
    await page.getByLabel('File content').fill('Temporary fixture')
    await page.getByRole('button', {name: 'Review operation'}).click()
    await page.getByText('Create or replace a UTF-8 workspace file.', {exact: true}).waitFor()
    await page.getByRole('link', {name: 'Approvals', exact: true}).click()
    await page.getByText('tool-smoke.txt', {exact: true}).waitFor()
    await page.getByRole('button', {name: 'Approve and run'}).click()
    await page.getByText('No pending tool requests for this session.', {exact: true}).waitFor()
    await page.getByRole('link', {name: 'Open Terminal', exact: true}).click()
    await page.getByRole('cell', {name: 'succeeded', exact: true}).waitFor()
    await page.getByRole('link', {name: 'Goals', exact: true}).click()
    await page.getByRole('heading', {name: 'Goals', exact: true}).waitFor()
    await page.getByLabel('Objective').fill('Record host evidence')
    await page.getByLabel('Success criteria, one per line').fill('Hardware inventory is present\nConversation inventory is present')
    await page.getByLabel('Conversation inventory', {exact: true}).check()
    await page.getByRole('button', {name: 'Create goal'}).click()
    await page.getByRole('button', {name: 'Edit plan', exact: true}).click()
    await page.getByLabel('Plan steps (JSON)').fill(JSON.stringify([
      {id: 'host', capability: 'hardware'}, {id: 'notes', capability: 'memory', depends_on: ['host']},
    ]))
    await page.getByRole('button', {name: 'Save plan changes'}).click()
    await page.getByText(/WAITING_FOR_APPROVAL · owner edited plan/).waitFor()
    await page.getByRole('link', {name: 'Approvals', exact: true}).click()
    await page.getByRole('link', {name: 'Goal plan · Record host evidence', exact: true}).click()
    await page.getByText(/WAITING_FOR_APPROVAL · owner edited plan/).waitFor()
    await page.getByRole('button', {name: 'Approve plan'}).click()
    const verify = page.getByRole('button', {name: 'Confirm criteria met'})
    await verify.waitFor({timeout: 15_000})
    await page.getByText('2 of 2 steps recorded', {exact: true}).waitFor()
    await verify.click()
    await page.getByText('COMPLETED', {exact: true}).waitFor()
    await page.getByRole('link', {name: 'Approvals', exact: true}).click()
    await page.getByText('No pending approvals on this page.', {exact: true}).waitFor()
    await page.getByRole('link', {name: 'Developer', exact: true}).click()
    await page.getByLabel('Workspace name').fill('Disposable dashboard fixture')
    await page.getByLabel('Source text').fill('answer = 1\n')
    await page.getByRole('button', {name: 'Import disposable snapshot'}).click()
    await page.getByLabel('Replacement text').fill('answer = 2\n')
    await page.getByRole('button', {name: 'Preview replacement'}).click()
    await page.locator('pre').filter({hasText: '+answer = 2'}).waitFor()
    await page.getByRole('link', {name: 'Approvals', exact: true}).click()
    await page.getByRole('link', {name: /Developer patch · Disposable dashboard fixture/}).click()
    await page.reload()
    await signIn()
    await page.locator('pre').filter({hasText: '+answer = 2'}).waitFor()
    await page.getByRole('button', {name: 'Approve and apply patch'}).click()
    await page.getByRole('heading', {name: 'Disposable dashboard fixture · r1'}).waitFor()
    await page.getByRole('button', {name: 'Check Python syntax'}).click()
    await page.locator('pre').filter({hasText: '"passed": true'}).waitFor()
    await page.getByRole('link', {name: 'Context', exact: true}).click()
    await page.getByLabel('Context note').fill('Disposable context note for review')
    await page.getByRole('button', {name: 'Save note'}).click()
    await page.getByText('Disposable context note for review', {exact: true}).waitFor()
    await page.getByRole('button', {name: 'Sign out', exact: true}).click()
    await page.getByRole('button', {name: 'Sign in', exact: true}).waitFor()
    console.log('Owner authentication smoke passed: sign-in, protected export, reload and sign-out.')
  }
  if (nativeSpeech) {
    await page.getByRole('link', {name: 'Voice', exact: true}).click()
    await page.getByRole('textbox', {name: 'Text to synthesize'}).fill('Hello world')
    await page.getByRole('button', {name: 'Generate audio'}).click()
    await page.locator('audio').waitFor()
    await page.getByRole('button', {name: 'Start recording'}).click()
    const stop = page.getByRole('button', {name: 'Stop and transcribe'})
    await stop.waitFor()
    await sleep(3700) // Supply the two-word audio fixture to the microphone path.
    const [transcribed] = await Promise.all([
      page.waitForResponse(response => response.url().includes('/api/voice/transcribe?'), {timeout: 7_000}),
      stop.click(),
    ])
    const result = await transcribed.json()
    assert.match(result.text || '', /hello world/i, JSON.stringify(result))
    await page.getByRole('status').filter({hasText: /hello world/i}).waitFor()
    console.log('Voice smoke passed: real en-US provider with virtual microphone input.')
  }
  assert.deepEqual(errors, [])
  console.log('Dashboard smoke passed: real API, portable home, persistence, navigation, export and mobile layout.')
} finally {
  await browser?.close()
  backend?.kill()
  await exited
  await rm(home, {recursive: true, force: true, maxRetries: 6, retryDelay: 150})
}
