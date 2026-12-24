# Hosted public demo

Live at <https://evidence-grounded-rag-liard.vercel.app/>.

The same pipeline as the local demo, with anonymous visitors instead of accounts.
Code: `rag_demo/hosted/` (API), `frontend/public-demo/` (page), `index.py` and
`vercel.json` (hosting). The local demo is unchanged and stays loopback-only.

| Part | Where |
|---|---|
| Page and API | Vercel project `evidence-grounded-rag`, region `sin1` |
| Database | Neon project `evidence-grounded-rag-demo`, database `rag_public_demo`, Singapore |
| Models | Gemini free tier: `gemini-embedding-001` and `gemini-3.5-flash-lite` |

## What a visitor can do

- Ask about three fictional sample PDFs, which the server indexes on first use.
- Upload up to three PDF or TXT files (2 MB, 40 passages, no scans) and ask about them.
- See each quote inside its passage, and the retrieval scores behind the answer.

## Limits and privacy

- **Per day:** 150 questions and 15 uploads in total; 25 questions and 4 uploads per
  visitor. Days are counted in Pacific time, like Gemini's quotas. Change them with
  `RAG_PUBLIC_QUESTIONS_PER_DAY`, `RAG_PUBLIC_QUESTIONS_PER_VISITOR`,
  `RAG_PUBLIC_UPLOADS_PER_DAY` and `RAG_PUBLIC_UPLOADS_PER_VISITOR`.
- **Cost:** the Gemini key must belong to a project with billing off. Then going over
  a quota gives an error, never a bill.
- **Isolation:** files belong to a random visitor ID, enforced in the queries and by
  row-level security. `rag_app` cannot bypass it.
- **Deletion:** sessions last two hours. Expired visitors and their text are deleted
  when the next visitor arrives, and by an hourly job (`/rag/cleanup`). Original files
  are never stored. Neon can restore deleted rows for a further six hours.
- **Network addresses** are never stored. The per-visitor counter is a keyed hash that
  changes daily and is deleted after about a week.
- Google may use free-tier text to improve its products. The page says so, and an
  upload needs the visitor's confirmation that nothing in it is private.

## Retrieval threshold

Passages scoring below 0.55 are not given to the model (`RAG_PUBLIC_MIN_SCORE`). This comes
from ten questions asked on 24 December 2026 against the sample documents with live Gemini:
off-topic questions peaked at 0.51, and "How many leave days can I carry over to next year?"
at 0.62, which the local demo's 0.65 wrongly rejected. It is a small check, not a calibration.

## Set up from scratch

1. Create an empty Neon database named `rag_public_demo`. Create the app role with SQL,
   not in the Neon console, because console roles can bypass row-level security:
   `CREATE ROLE rag_app LOGIN PASSWORD '...' NOBYPASSRLS;`
2. As the database owner, apply `rag_demo/schema.sql`, then `rag_demo/hosted/schema_public.sql`.
3. In Vercel, set two sensitive variables: `RAG_PUBLIC_DATABASE_URL` (the pooled
   connection string for `rag_app`, ending in `?sslmode=require`) and `RAG_GEMINI_API_KEY`.
4. Deploy, then open `/rag/status`. It reports the database, whether a key is set, and
   how many samples are indexed.

To replace a sample document, change `rag_demo/hosted/make_samples.py`, run it, and
delete the old row from `rag_demo.documents`. A changed file with the same name is not
re-indexed by itself.

## Test

```bash
python -I -B rag_demo/run_tests.py                                   # offline
RAG_TEST_ADMIN_URL=postgresql://postgres@127.0.0.1:5432/postgres \
  python -B -m unittest rag_demo.tests_database.test_public_database  # throwaway pgvector server
npm --prefix frontend test
npm --prefix frontend run build:public
```
