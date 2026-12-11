// Non-persistent browser worker for one approved loopback origin.
import {chromium} from 'playwright-core'

const data = []
let size = 0
for await (const chunk of process.stdin) {
  size += chunk.length
  if (size > 8192) process.exit(2)
  data.push(chunk)
}
const request = JSON.parse(Buffer.concat(data).toString('utf8'))
const origin = new URL(request.url).origin
const allowed = value => {
  try {
    const url = new URL(value)
    return url.origin === origin && url.protocol === 'http:' && !url.username && !url.password
  } catch {
    return false
  }
}
const browser = await chromium.launch({
  ...(request.executable ? {executablePath: request.executable} : {channel: 'msedge'}),
  chromiumSandbox: true, timeout: 5000,
})
try {
  const context = await browser.newContext({
    // Script execution is enabled only for a separately approved button click.
    javaScriptEnabled: request.action === 'browser.click', serviceWorkers: 'block', acceptDownloads: false,
    viewport: {width: 900, height: 620}, deviceScaleFactor: 1,
  })
  // Navigation redirects may retain the first route, so disable automatic
  // redirects by prefetching every routed HTTP request through the same gate.
  await context.route('**/*', async route => {
    if (!allowed(route.request().url()) || route.request().method() !== 'GET') {
      return route.abort()
    }
    const response = await route.fetch({maxRedirects: 0, timeout: 4000})
    if (response.status() >= 300 && response.status() < 400) return route.abort()
    await route.fulfill({response})
  })
  await context.routeWebSocket('**/*', socket => socket.close())
  const page = await context.newPage()
  page.setDefaultTimeout(4000)
  await page.goto(request.url, {waitUntil: 'domcontentloaded'})
  if (request.action === 'browser.follow') {
    const href = await page.getByRole('link', {name: request.link, exact: true}).getAttribute('href')
    const target = new URL(href, page.url()).href
    if (!allowed(target)) throw new Error('The link leaves the approved origin')
    await page.goto(target, {waitUntil: 'domcontentloaded'})
  }
  if (request.action === 'browser.click') {
    const button = page.getByRole('button', {name: request.link, exact: true})
    if (await button.count() !== 1) throw new Error('Expected exactly one button with that accessible name')
    await button.click()
  }
  if (request.action === 'browser.screenshot') {
    process.stdout.write(JSON.stringify({png: (await page.screenshot()).toString('base64')}))
  } else {
    const text = await page.locator('body').innerText()
    process.stdout.write(JSON.stringify({url: page.url(), title: await page.title(), text: text.slice(0, 8000)}))
  }
} finally {
  await browser.close()
}
