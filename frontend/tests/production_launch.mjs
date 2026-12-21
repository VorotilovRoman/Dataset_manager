// Production browser smoke. Only an ephemeral ticket is read from stdin.
import { chromium } from '@playwright/test'

let ticket = ''
for await (const chunk of process.stdin) ticket += chunk
ticket = ticket.trim()
if (!/^[a-f0-9]{64}$/.test(ticket)) throw new Error('Invalid fixture ticket')
const browser = await chromium.launch({ headless: true })
try {
  const page = await browser.newPage()
  const ready = page.waitForResponse(response =>
    new URL(response.url()).pathname === '/api/v1/storage/status' && response.status() === 200,
    { timeout: 20_000 })
  await Promise.all([ready, page.goto('http://127.0.0.1:8000/#idm-launch=' + ticket)])
  await page.getByRole('button', { name: 'Отключиться', exact: true }).waitFor({ timeout: 20_000 })
  if (new URL(page.url()).hash) throw new Error('Ticket fragment not cleared')
  const replay = await browser.newPage()
  await replay.goto('http://127.0.0.1:8000/#idm-launch=' + ticket)
  await replay.getByRole('heading', { name: 'Подключение к API' }).waitFor({ timeout: 20_000 })
  // The rejected exchange is asynchronous; require a real 403 response as well.
  const denied = await replay.evaluate(async value =>
    (await fetch('/__idm/launch/exchange', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ticket: value })
    })).status, ticket)
  if (denied !== 403) throw new Error('Ticket replay was not rejected')
  console.log('[PRODUCTION BROWSER PASS]')
} catch {
  console.error('[PRODUCTION BROWSER FAIL] Login, status or replay check failed')
  process.exitCode = 1
} finally {
  await browser.close()
}
