import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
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
let backend, exited, browser
try {
  await mkdir(config)
  await writeFile(join(config, 'runtime-defaults.json'), JSON.stringify({port}))
  backend = spawn(process.env.INDUS_SMOKE_PYTHON || (process.platform === 'win32'
    ? '../.venv/Scripts/python.exe' : '../.venv/bin/python'), [
    '-c', 'from indus.main import main; main()', '--home', home,
  ], {stdio: 'inherit'})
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
  browser = await chromium.launch(process.env.INDUS_SMOKE_BROWSER
    ? {executablePath: process.env.INDUS_SMOKE_BROWSER} : {channel: 'msedge'})
  const page = await browser.newPage({viewport: {width: 1150, height: 850}})
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  await page.goto(base)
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
  await page.getByRole('button', {name: 'Dashboard smoke'}).click()
  await page.getByText('Local persistence test', {exact: true}).waitFor()
  const [download] = await Promise.all([
    page.waitForEvent('download'), page.getByRole('link', {name: 'Export'}).click(),
  ])
  assert.match(download.suggestedFilename(), /^[0-9a-f]{32}\.json$/)
  await page.setViewportSize({width: 390, height: 800})
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth))
  for (const name of ['Voice', 'Agents', 'Projects', 'Workflows', 'Terminal', 'Memory',
    'Plugins', 'Hardware', 'Security', 'Settings', 'Updates and recovery']) {
    await page.getByRole('link', {name, exact: true}).click()
    await page.getByRole('heading', {name, exact: true, level: 1}).waitFor()
  }
  assert.deepEqual(errors, [])
  console.log('Dashboard smoke passed: real API, portable home, persistence, navigation, export and mobile layout.')
} finally {
  await browser?.close()
  backend?.kill()
  await exited
  await rm(home, {recursive: true, force: true})
}
