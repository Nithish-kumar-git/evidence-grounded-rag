import React, { useEffect, useMemo, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/newsreader/wght.css'
import '@fontsource-variable/mona-sans/wght.css'
import { createClient, excerpt, fileProblem } from './api.js'
import './style.css'

const REPOSITORY = 'https://github.com/Nithish-kumar-git/evidence-grounded-rag'
const PORTFOLIO = 'https://nithish-portfolio-seven.vercel.app'

const SAMPLES = {
  'asterline-employee-handbook.pdf': 'Employee handbook',
  'harbor-home-insurance.pdf': 'Home insurance policy',
  'brewmate-300-manual.pdf': 'Coffee machine manual',
}
const QUESTIONS = [
  'How many leave days can I carry over to next year?',
  'My laptop was stolen from a parked car. Is it covered?',
  'What should I do when the coffee machine shows E3?',
  'What does the coffee machine cost?',
]

// Text files have no pages, so only PDFs name one.
const place = item => `${SAMPLES[item.filename] || item.filename}${/\.pdf$/i.test(item.filename) ? `, page ${item.page}` : ''}`

function Citation({ citation, sample }) {
  const text = excerpt(citation.passage, citation.quote)
  return <li className="citation">
    <p className="citation-source"><span>{place(citation)}</span>
      {sample && <a href={`/samples/${citation.filename}#page=${citation.page}`} target="_blank" rel="noreferrer">Open the page</a>}</p>
    <blockquote>{text.before}<mark>{text.quote}</mark>{text.after}</blockquote>
  </li>
}

function Scores({ result }) {
  if (!result.retrieval.length) return null
  return <details className="scores">
    <summary>How it searched</summary>
    <p>These passages were the closest in meaning to your question. Only those scoring {result.min_score.toFixed(2)} or higher were given to the model.</p>
    <table><thead><tr><th scope="col">Passage</th><th scope="col">Score</th><th scope="col">Used</th></tr></thead>
      <tbody>{result.retrieval.map((item, index) => <tr key={index}>
        <td>{place(item)}</td><td>{item.score.toFixed(2)}</td><td>{item.used ? 'Yes' : 'No'}</td>
      </tr>)}</tbody></table>
  </details>
}

function Answer({ result, sample }) {
  const citations = result.citations.filter((item, index, all) =>
    all.findIndex(other => other.quote === item.quote && other.source === item.source) === index)
  return <article className="answer">
    <p className="asked">{result.question}</p>
    {result.abstained
      ? <><h2>The documents don’t answer that.</h2><p>No passage supported an answer, so the demo didn’t guess.</p></>
      : <><p className="answer-text">{result.answer}</p>
        <h3>{citations.length === 1 ? 'Where it says so' : 'Where they say so'}</h3>
        <ol className="citations">{citations.map((citation, index) => <Citation key={index} citation={citation} sample={sample} />)}</ol></>}
    <Scores result={result} />
  </article>
}

function Upload({ client, documents, setDocuments, busy, run }) {
  const [file, setFile] = useState(null)
  const [consent, setConsent] = useState(false)
  const input = useRef(null)
  const problem = file ? fileProblem(file) : ''
  return <>
    {documents.length > 0 && <ul className="documents">{documents.map(document => <li key={document.id}>
      <span>{document.filename}</span>
      <button type="button" className="text-button" disabled={Boolean(busy)} aria-label={`Delete ${document.filename}`}
        onClick={() => run('Deleting', async () => { await client.remove(document.id); setDocuments(await client.documents()) })}>Delete</button>
    </li>)}</ul>}
    {documents.length < 3 && <form className="upload" onSubmit={event => {
      event.preventDefault()
      run('Reading your document', async () => {
        await client.upload(file)
        setFile(null); setConsent(false); input.current.value = ''
        setDocuments(await client.documents())
      })
    }}>
      <label htmlFor="file">Add a PDF or TXT file</label>
      <input id="file" ref={input} type="file" accept=".pdf,.txt,application/pdf,text/plain" disabled={Boolean(busy)}
        aria-describedby="file-help" onChange={event => setFile(event.target.files[0] || null)} />
      <p id="file-help" className="help">Up to 2 MB and about 10 pages of text. Scanned pages won’t work.</p>
      {problem && <p className="problem" role="alert">{problem}</p>}
      <label className="consent"><input type="checkbox" checked={consent} disabled={Boolean(busy)} onChange={event => setConsent(event.target.checked)} />
        <span>This file contains nothing private. Its text is sent to Google’s Gemini, which may use it to improve Google products.</span></label>
      <button disabled={!file || Boolean(problem) || !consent || Boolean(busy)}>{busy === 'Reading your document' ? 'Reading…' : 'Add document'}</button>
    </form>}
    <p className="help">Only you can see your files. Your session lasts two hours. After that they can’t be opened, and they’re erased within a day.</p>
  </>
}

function App() {
  const client = useMemo(() => createClient(), [])
  const [source, setSource] = useState('samples')
  const [samples, setSamples] = useState(null)
  const [documents, setDocuments] = useState([])
  const [question, setQuestion] = useState('')
  const [results, setResults] = useState({})
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [left, setLeft] = useState(null)
  const working = useRef(false)
  const answerArea = useRef(null)
  const result = results[source]
  const ready = source === 'samples' ? Boolean(samples?.length) : documents.length > 0

  async function run(label, action) {
    if (working.current) return
    working.current = true
    setBusy(label); setError('')
    try { await action() } catch (failure) { setError(failure.message) } finally { working.current = false; setBusy('') }
  }
  function load() {
    return run('Opening the documents', async () => {
      setSamples(await client.samples())
      setDocuments(await client.documents())
    })
  }
  useEffect(() => {
    client.onSessionRenewed(() => { setDocuments([]); setResults(previous => ({ samples: previous.samples })) })
    load()
  }, [client])

  function ask(text) {
    const asked = text.trim()
    if (!asked) return
    run('Searching the documents', async () => {
      setResults(previous => ({ ...previous, [source]: null }))
      const answer = await client.ask(asked, source)
      setResults(previous => ({ ...previous, [source]: { ...answer, question: asked } }))
      setLeft(answer.questions_left)
      requestAnimationFrame(() => answerArea.current?.scrollIntoView({ block: 'nearest', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }))
    })
  }

  return <>
    <header className="site"><span>Evidence Grounded RAG</span><a href={REPOSITORY}>Code on GitHub</a></header>
    <main>
      <div className="intro"><h1>Ask a document. <br />See the line it came from.</h1>
        <p>Every answer quotes its source, and each quote is checked against the document before you see it. If the answer isn’t there, the demo tells you.</p></div>
      <div className="desk">
        <section className="shelf" aria-label="Documents">
          <div className="switch" role="group" aria-label="Which documents to ask">
            <button type="button" aria-pressed={source === 'samples'} onClick={() => { setSource('samples'); setError('') }}>Sample documents</button>
            <button type="button" aria-pressed={source === 'mine'} onClick={() => { setSource('mine'); setError('') }}>Your own</button>
          </div>
          {source === 'samples'
            ? <><ul className="documents">{Object.entries(SAMPLES).map(([filename, title]) => <li key={filename}>
                <span>{title}</span><a href={`/samples/${filename}`} target="_blank" rel="noreferrer" aria-label={`Read the ${title.toLowerCase()} (PDF)`}>Read</a></li>)}</ul>
              <p className="help">Three short documents about companies that don’t exist.</p></>
            : <Upload client={client} documents={documents} setDocuments={list => { setDocuments(list); setResults(previous => ({ ...previous, mine: null })) }} busy={busy} run={run} />}
        </section>
        <section className="ask" aria-label="Question and answer">
          <form onSubmit={event => { event.preventDefault(); ask(question) }}>
            <label htmlFor="question">Your question</label>
            <textarea id="question" rows={2} maxLength={500} value={question} onChange={event => setQuestion(event.target.value)}
              placeholder={source === 'samples' ? 'Ask about leave, insurance cover or the coffee machine' : 'Ask about the files you added'}
              onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); if (ready) ask(question) } }} />
            <div className="ask-row"><button disabled={!ready || !question.trim() || Boolean(busy)}>{busy === 'Searching the documents' ? 'Searching…' : 'Ask'}</button>
              {left !== null && <span className="help">{left} {left === 1 ? 'question' : 'questions'} left today</span>}</div>
          </form>
          {source === 'samples' && <div className="suggestions"><p className="help">Or try one of these. The last one has no answer in the documents.</p>
            <ul>{QUESTIONS.map(text => <li key={text}><button type="button" disabled={!ready || Boolean(busy)} onClick={() => { setQuestion(text); ask(text) }}>{text}</button></li>)}</ul></div>}
          {source === 'mine' && !documents.length && !busy && <p className="help">Add a document first, then ask about it here.</p>}
          {error && <div className="problem" role="alert"><p>{error}</p>{!samples?.length && !busy && <button type="button" className="text-button" onClick={load}>Try again</button>}</div>}
          <div ref={answerArea} aria-live="polite">
            {busy && <p className="working">{busy}…</p>}
            {result && <Answer result={result} sample={source === 'samples'} />}
          </div>
        </section>
      </div>
      <section className="method"><h2>How an answer is made</h2>
        <ol><li><h3>Search</h3><p>The document is split into passages. Each one is stored in Postgres as a list of numbers that captures its meaning, and your question is matched against them.</p></li>
          <li><h3>Answer</h3><p>Gemini gets only the closest passages, and must quote the words that support what it says.</p></li>
          <li><h3>Check</h3><p>The server looks for every quote in the original passage. If one is missing or changed, the whole answer is thrown away.</p></li></ol>
        <p className="help">A correct quote doesn’t guarantee a correct answer, so read the source before you rely on it.</p></section>
    </main>
    <footer><p>Built by <a href={PORTFOLIO}>Nithish Kumar V</a> with Python, FastAPI, pgvector and React.</p></footer>
  </>
}

createRoot(document.getElementById('root')).render(<App />)
