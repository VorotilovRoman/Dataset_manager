// One exchange per page load, including React StrictMode's repeated effects.
let exchange: Promise<string | null> | undefined

export function localLaunch(): Promise<string | null> {
  if (exchange) return exchange
  const match = /^#idm-launch=([a-f0-9]{64})$/.exec(window.location.hash)
  if (!match || !/^http:\/\/127\.0\.0\.1:80(?:0[0-9]|10)$/.test(window.location.origin)) {
    return Promise.resolve(null)
  }
  window.history.replaceState(null, '', window.location.pathname + window.location.search)
  exchange = fetch('/__idm/launch/exchange', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ticket: match[1] }),
    cache: 'no-store',
    redirect: 'error',
    credentials: 'omit',
  }).then(async response => {
    if (!response.ok) return null
    const data = await response.json() as { token?: unknown }
    return typeof data.token === 'string' && data.token.length >= 12 ? data.token : null
  }).catch(() => null)
  return exchange
}
