const TOKEN = 'rag-demo-session'
const PATHS = /^\/rag\/(session|samples|documents(?:\/[a-f0-9-]{36})?|ask)$/
export const MAX_FILE_BYTES = 2 * 1024 * 1024

async function send(path, { method = 'GET', token, json, file, fetchImpl, deadlineMs }) {
  if (!PATHS.test(path)) throw new Error('Unknown request.')
  const headers = {}
  if (token) headers.Authorization = `Bearer ${token}`
  if (json) headers['Content-Type'] = 'application/json'
  if (file) {
    headers['Content-Type'] = /\.pdf$/i.test(file.name) ? 'application/pdf' : 'text/plain'
    headers['X-Upload-Consent'] = 'true'
  }
  let response
  try {
    response = await fetchImpl(file ? `${path}?filename=${encodeURIComponent(file.name)}` : path, {
      method, headers, body: file || (json && JSON.stringify(json)), cache: 'no-store', credentials: 'same-origin',
      signal: AbortSignal.timeout(deadlineMs),
    })
  } catch (error) {
    throw new Error(error?.name === 'TimeoutError'
      ? 'That took too long. Try again in a moment.'
      : 'The demo could not be reached. Check your connection and try again.')
  }
  const result = await response.json().catch(() => null)
  if (response.ok && result && typeof result === 'object') return result
  const failure = new Error(typeof result?.detail === 'string' ? result.detail : 'Something went wrong. Try again in a moment.')
  failure.status = response.status
  throw failure
}

/** One anonymous session per browser tab. An ended session is replaced once, silently. */
export function createClient({ fetchImpl = (...args) => globalThis.fetch(...args), storage = globalThis.sessionStorage, deadlineMs = 58000 } = {}) {
  let token = storage?.getItem(TOKEN) || null
  let starting = null
  let onRenewed = () => {}

  function start() {
    starting ||= send('/rag/session', { method: 'POST', fetchImpl, deadlineMs }).then(session => {
      token = session.token
      storage?.setItem(TOKEN, token)
      return session
    }).finally(() => { starting = null })
    return starting
  }

  async function request(path, options = {}) {
    if (!token) await start()
    const used = token
    try {
      return await send(path, { ...options, token: used, fetchImpl, deadlineMs })
    } catch (error) {
      if (error.status !== 401) throw error
      if (token === used) { token = null; storage?.removeItem(TOKEN) }
      if (!token) await start()
      onRenewed()
      if (options.method === 'DELETE') return { deleted: true } // It went with the old session.
      return send(path, { ...options, token, fetchImpl, deadlineMs })
    }
  }

  return {
    onSessionRenewed(callback) { onRenewed = callback },
    samples: () => request('/rag/samples').then(result => result.documents),
    documents: () => request('/rag/documents').then(result => result.documents),
    upload: file => request('/rag/documents', { method: 'POST', file }),
    remove: id => request(`/rag/documents/${id}`, { method: 'DELETE' }),
    ask: (question, source) => request('/rag/ask', { method: 'POST', json: { question, source } }),
  }
}

export function fileProblem(file) {
  if (!file) return 'Choose a file first.'
  if (!/\.(pdf|txt)$/i.test(file.name)) return 'Only PDF and TXT files work here.'
  if (file.size === 0) return 'That file is empty.'
  if (file.size > MAX_FILE_BYTES) return 'That file is larger than 2 MB.'
  if (file.name.length > 100) return 'That file name is too long. Rename it and try again.'
  return ''
}

/** Split a passage around its quote, keeping a little context on both sides. */
export function excerpt(passage, quote, context = 180) {
  const start = passage.indexOf(quote)
  if (start < 0) return { before: '', quote, after: '' }
  const end = start + quote.length
  let from = Math.max(0, start - context)
  let to = Math.min(passage.length, end + context)
  if (from > 0) { const space = passage.indexOf(' ', from); from = space >= 0 && space < start ? space + 1 : start }
  if (to < passage.length) { const space = passage.lastIndexOf(' ', to); to = space > end ? space : end }
  return { before: (from > 0 ? '… ' : '') + passage.slice(from, start), quote, after: passage.slice(end, to) + (to < passage.length ? ' …' : '') }
}
