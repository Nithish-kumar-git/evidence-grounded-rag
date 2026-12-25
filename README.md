# Evidence Grounded RAG

[![CI](https://github.com/Nithish-kumar-git/evidence-grounded-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/Nithish-kumar-git/evidence-grounded-rag/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Ask questions about PDF and TXT documents and see the exact passages behind each
answer. Every citation is checked against the retrieved text before it is shown,
and the app declines to answer when the evidence is not there.

**[Try the live demo](https://evidence-grounded-rag-liard.vercel.app/)** with the sample documents or your own PDF. No sign-in.

[Case study](https://nithish-portfolio-seven.vercel.app/work/rag/) · [Project handoff](docs/PROJECT_HANDOFF.md) · [Changelog](CHANGELOG.md)

**Stack:** Python, FastAPI, React, PostgreSQL with pgvector, Gemini

[![The demo answering a question about leave, with the supporting line highlighted in the employee handbook](docs/screenshots/demo.png)](https://evidence-grounded-rag-liard.vercel.app/)

*The hosted demo's interface with a fictional document, showing an answer it gave with
live Gemini.*

## How it works

```mermaid
flowchart LR
    A[PDF / TXT] --> B[Isolated extraction process]
    B --> C[Chunks with page numbers]
    C --> D[Gemini embeddings]
    D --> E[(PostgreSQL + pgvector)]
    Q[Question] --> F[Owner-scoped vector search]
    E --> F
    F -->|score below threshold| X[Abstain]
    F --> G[Gemini answer + citations as JSON]
    G --> H{Source index and quote<br/>match retrieved text?}
    H -->|yes| I[Answer with evidence]
    H -->|no| X
```

## What it demonstrates

- **Checked citations:** each quote must be an exact substring of a passage that was actually retrieved.
- **Abstention:** weak or missing evidence gives "Insufficient evidence", not a guess.
- **Untrusted input handling:** PDFs are parsed in a separate process with time and memory limits.
- **Isolation:** documents are scoped to their owner in the API and by row-level security in the database.
- **Offline tests:** the backend suite blocks network and database access and runs on every pull request.

## Limits

This is a demo, not a production service. It runs locally, and a hosted version for
visitors has its own limits and privacy rules ([details](docs/PUBLIC_DEMO.md)). Use
documents with nothing private in them. A valid quote does not prove that an
answer is correct, and the retrieval threshold is not calibrated beyond a
[small check](docs/PUBLIC_DEMO.md#retrieval-threshold). The hosted version was tested
against live Gemini and pgvector on 24 December 2026; the local one was not.

## Install and check

Requires Python 3.12+ and Node.js 22+. Run from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r rag_demo/requirements.txt
npm --prefix frontend ci
.\.venv\Scripts\python.exe -I -B rag_demo/run_tests.py
npm --prefix frontend test
npm --prefix frontend run check
npm --prefix frontend run build
```

## Run locally

First confirm the existing dedicated RAG database is available; it is not created
or initialized by installation. **Do not rerun `rag_demo/schema.sql` against the
already initialized database.** No finance database or credentials are required.

```powershell
.\.venv\Scripts\python.exe -B -m rag_demo.run_local
```

Enter the dedicated local app-role password and separate Gemini demo key only in
the launcher's private prompts. It saves neither and loads no `.env` file. It fixes
the DB to `127.0.0.1:5544`, `fft_rag_demo`, role `rag_app`, API to loopback port 8001,
and defaults to answer model `gemini-3.5-flash-lite`. `RAG_ANSWER_MODEL` is an
optional process-only override. Embeddings require `gemini-embedding-001` with 768
dimensions and the existing database contract. Model access is credential-specific.

In another terminal, from the repository root:

```powershell
npm --prefix frontend run dev
```

Open [the local UI](http://127.0.0.1:5174/rag-demo.html). Use a new synthetic account,
harmless documents and questions only. Uploads/questions are sent to Gemini.
Inspect citations, test an unsupported question, and perform reviewed owner-scoped
cleanup after rehearsals.

## More detail

- [Hosted public demo](docs/PUBLIC_DEMO.md): what visitors can do, limits, privacy and setup.
- [Project handoff](docs/PROJECT_HANDOFF.md): current state and next steps.
- [Operator guide](rag_demo/README.md): limits, configuration, database prerequisites, evaluation and cleanup.
- [October 2026 session record](docs/RAG_PROJECT_HANDOFF.md): detailed history.

## License

Project code and documentation are offered under the [MIT License](LICENSE),
Copyright (c) 2026 Nithish Kumar V. Dependencies retain their own licenses; this
license does not relicense third-party packages, data or assets. See the handoff
for the source-only license review and remaining publication steps.
