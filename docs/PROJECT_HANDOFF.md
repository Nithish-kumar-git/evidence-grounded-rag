# Evidence-Grounded RAG — project handoff

**Last updated: 25 December 2026.** Start here. The long session record [RAG_PROJECT_HANDOFF.md](RAG_PROJECT_HANDOFF.md) (Oct 2026) and the operator guide [rag_demo/README.md](../rag_demo/README.md) hold the detail. Where they disagree with this file, this file wins.

> **Correction:** the October handoff says publication to GitHub "has not occurred" and needs approval. That is out of date: this repository has been **public on GitHub since 16 Oct 2026** (initial commit `3997dea`).

## 1. Summary

A document question-answering demo with a public hosted version and a local one. In the local version you upload synthetic PDF/TXT documents, ask questions and get answers whose citations and exact quote substrings are validated against retrieved passages; it abstains when evidence is insufficient. The local demo stays loopback-only. The hosted version is live at <https://evidence-grounded-rag-liard.vercel.app/>; its limits, privacy rules and setup are in [PUBLIC_DEMO.md](PUBLIC_DEMO.md).

| Layer | Technology |
|---|---|
| API | FastAPI 0.133 / Starlette 1.3.1 on `127.0.0.1:8001` (`rag_demo/`) |
| PDF parsing | `pypdf` 7.4.2 in a separate worker process (`pdf_worker.py`) |
| Storage | PostgreSQL + pgvector (local Docker), `rag_demo/schema.sql` |
| Models | Gemini `gemini-embedding-001` (768-d) and `gemini-3.5-flash-lite` |
| UI | React 18 + Vite 6.4.6 (`frontend/`, `rag-demo.html` on port 5174) |
| CI / hosting | GitHub Actions `ci.yml` (offline tests, build, audits) / Vercel, deployed on every push to `main`, with a separate Neon Postgres database |

## 2. State (25 Dec 2026)

- 24 Dec: public demo released ([PR #2](https://github.com/Nithish-kumar-git/evidence-grounded-rag/pull/2)).
- 21 Dec: `main` was [`0f10d72`](https://github.com/Nithish-kumar-git/evidence-grounded-rag/commit/0f10d72) (22 Oct, Docker-daemon blocker notes) before this update.
- 21 Dec: **vite 6.4.4 → 6.4.6** (critical dev-server RCE GHSA-p4f5-76q4-ffq7 and `server.fs.deny` bypass), **semver** patch, **pypdf 6.20.1 → 6.21.4** (12 CVEs).
- 24 Dec: **pypdf 6.21.4 → 7.4.2** (CVE-2026-150312, plus later memory limits for hostile PDFs).
- Live end-to-end verification (Docker + Gemini) is still **blocked** on the local Docker daemon (Oct 2026 notes) — never completed locally. The hosted demo passed a live check with Gemini and Neon pgvector on 24 Dec 2026.

## 3. Tests

Latest recorded totals with the hosted demo (24 Dec 2026): **96 backend, 16 frontend, and 6 against a real pgvector database**. The table is the earlier local-demo run of 21 Dec.

| Check | Result |
|---|---|
| `python rag_demo/run_tests.py` (network blocked, fakes) | 77 tests OK; mock retrieval Hit@1 = 1.0 |
| `npm --prefix frontend test` | 10/10 |
| `npm --prefix frontend run build` | OK |
| `npm audit` | 0 vulnerabilities |
| `pip-audit` (direct pins) | clean. No transitive Python lock is committed, so transitive deps are not audited. |

## 4. Outstanding work

1. Restore Docker Desktop and run one live verification (pgvector + Gemini) with a dedicated demo key.
   - **Requirements:** Docker Desktop running (Postgres + pgvector), a Gemini API key entered through the README's private prompt (never committed), owner approval of paid calls, and cleanup afterwards (delete the evaluation documents and the container).
   - **Size:** `rag_demo/evaluation/corpus.json` is synthetic only: 30 questions and an ~8.7 KB corpus. Each question makes 1 query embedding and 1 generation (top-5 chunks of 900 characters; about 2,000 input and 400 output tokens).
   - **Cost estimate (22 Dec 2026):** about 60k input and 12k output tokens per full run. At Google's listed Flash-Lite prices (input about $0.30 per 1M tokens; pages disagree, so check before running), that is **under $0.05 per run**. The free tier may cover it.
2. Commit a hashed Python lock (`pip-compile --generate-hashes`).
3. Finora's `rag_demo/` is a copy of this code; keep this repo canonical.

## 5. Development

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r rag_demo/requirements.txt
npm --prefix frontend ci
.\.venv\Scripts\python.exe rag_demo/run_tests.py
npm --prefix frontend test
```

Live mode needs a local pgvector database and a Gemini key in the environment (see `rag_demo/README.md`); never commit keys or use real personal documents.

## 6. Known limitations / risks

Retrieval threshold (0.65) is uncalibrated; citation validation proves quotes exist, not that answers are semantically correct; single-user local auth only.

## 7. Links

[Repository](https://github.com/Nithish-kumar-git/evidence-grounded-rag) · [changelog](../CHANGELOG.md) · ecosystem overview: the owner's private `MASTER_PROJECT_STATUS.md` · Local working copies: see master status (Desktop copy holds an uncommitted handoff edit).
