import assert from 'node:assert/strict'
import test from 'node:test'
import { createClient, excerpt, fileProblem } from '../public-demo/api.js'

const reply = (status, body) => ({ ok: status < 400, status, json: async () => body })
function storage() {
  const values = new Map()
  return { getItem: key => values.get(key) ?? null, setItem: (key, value) => values.set(key, value), removeItem: key => values.delete(key) }
}

test('one session is started and reused', async () => {
  const calls = []
  const client = createClient({ storage: storage(), fetchImpl: async (path, options) => {
    calls.push([path, options.headers.Authorization])
    return path === '/rag/session' ? reply(201, { token: 'one' }) : reply(200, { documents: [] })
  } })
  await Promise.all([client.samples(), client.documents()])
  assert.deepEqual(calls.filter(([path]) => path === '/rag/session').length, 1)
  assert.ok(calls.slice(1).every(([, authorization]) => authorization === 'Bearer one'))
})

test('an ended session is replaced once and the request repeated', async () => {
  const saved = storage(); saved.setItem('rag-demo-session', 'old')
  let renewed = 0
  const client = createClient({ storage: saved, fetchImpl: async (path, options) => {
    if (path === '/rag/session') return reply(201, { token: 'new' })
    return options.headers.Authorization === 'Bearer new' ? reply(200, { answer: 'yes' }) : reply(401, { detail: 'ended' })
  } })
  client.onSessionRenewed(() => { renewed += 1 })
  assert.deepEqual(await client.ask('Why?', 'samples'), { answer: 'yes' })
  assert.equal(renewed, 1)
  assert.equal(saved.getItem('rag-demo-session'), 'new')
})

test('server messages are shown and other failures get a plain one', async () => {
  const client = answer => createClient({ storage: storage(), fetchImpl: async path => path === '/rag/session' ? reply(201, { token: 'x' }) : answer() })
  await assert.rejects(client(() => reply(429, { detail: 'All used.' })).samples(), /All used\./)
  await assert.rejects(client(() => ({ ok: false, status: 502, json: async () => { throw new Error('html') } })).samples(), /Something went wrong/)
  await assert.rejects(client(() => { throw new TypeError('failed') }).samples(), /could not be reached/)
})

test('uploads send the raw file with its type and consent', async () => {
  let sent
  const file = { name: 'my notes.pdf', size: 10 }
  const client = createClient({ storage: storage(), fetchImpl: async (path, options) => {
    if (path === '/rag/session') return reply(201, { token: 'x' })
    sent = { path, options }; return reply(201, { id: '1' })
  } })
  await client.upload(file)
  assert.equal(sent.path, '/rag/documents?filename=my%20notes.pdf')
  assert.equal(sent.options.headers['Content-Type'], 'application/pdf')
  assert.equal(sent.options.headers['X-Upload-Consent'], 'true')
  assert.equal(sent.options.body, file)
})

test('file problems are found before uploading', () => {
  assert.equal(fileProblem({ name: 'a.PDF', size: 5 }), '')
  assert.match(fileProblem({ name: 'a.docx', size: 5 }), /PDF and TXT/)
  assert.match(fileProblem({ name: 'a.txt', size: 0 }), /empty/)
  assert.match(fileProblem({ name: 'a.txt', size: 3 * 1024 * 1024 }), /2 MB/)
})

test('excerpts keep the quote exact and cut the context at words', () => {
  const passage = `${'before '.repeat(60)}the exact quote${' after'.repeat(60)}`
  const { before, quote, after } = excerpt(passage, 'the exact quote', 20)
  assert.equal(quote, 'the exact quote')
  assert.match(before, /^… (before )+$/)
  assert.match(after, /^( after)+ …$/)
  assert.deepEqual(excerpt('Short quote here.', 'quote'), { before: 'Short ', quote: 'quote', after: ' here.' })
})
