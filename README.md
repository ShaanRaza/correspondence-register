# Correspondence Register

An evidence-grade **document-intelligence system** for contractor correspondence on Indian national-highway projects. It ingests scanned and bilingual (English + Devanagari) letters, uses an LLM to extract reference numbers, dates, chainages and contract clauses, **proves every extracted value against the source page**, links letters into citation threads, and reconstructs the dated chronology of a dispute with exact elapsed days.

Built as a pre-sales demo for contractors who today keep this register by hand in Excel and use it to argue extension-of-time claims before arbitral tribunals.

**Live demo:** https://correspondence-register.onrender.com (free-tier hosting, so the first request may take a minute to wake up)

> **It is deliberately not a chatbot over documents.** A free-answering assistant is interpretation, and a claims tool has no standing to interpret. The LLM *extracts*; the database *computes*; every result is cited to the exact letter and page it came from.

## The core idea: the LLM proposes, the source page decides

```
PDF → S0 intake → S1 rasterize → S2 OCR → S3 LLM extract → S4 verbatim validate → S5 map to page
    → S6 assemble letters → S7 link citations / threads → S8 publish (one transaction)
```

1. **OCR supplies geometry.** Tesseract (English + Hindi) returns word tokens with bounding boxes and character offsets.
2. **The LLM supplies meaning.** A structured-output call extracts fields, and every field must carry the **exact verbatim substring** it was read from.
3. **A deterministic check closes the loop.** If the returned substring is not present in the OCR text (compared after Unicode NFC normalisation, which matters for Devanagari), the field is rejected and the document is flagged `Needs review`. A fabricated value never becomes a fact.
4. **Click-to-source.** Because each field is anchored to token boxes, any value in the UI opens the original scanned page with that value highlighted.

## Features

- **Filterable register** of every letter on a package: server-side filters by chainage range, date range, direction and counterparty
- **Thread view** with a chronology and elapsed days. A latency figure never appears without both dated endpoints that produced it
- **Citation linking** between letters via reference-number matching (OCR-tolerant, serial-anchored) with a **human-review queue** for ambiguous matches
- **Extraction triage:** documents that failed validation are surfaced, not hidden
- **Immutable originals:** SHA-256 identity, duplicate and near-duplicate detection, database triggers that reject any `UPDATE`/`DELETE` on stored documents, and the hash re-verified before a document is served as evidence
- **Cited retrieval** over the register (reference, party, clause, free text). Results always name the letters they came from
- Background uploads with job polling, per-user ownership of registers, accounts with argon2id password hashing, rate limiting

## Architecture

```mermaid
flowchart LR
    U[Browser: React + TypeScript] -->|REST| A[FastAPI]
    A --> J[(Postgres job queue<br/>SKIP LOCKED)]
    J --> P[Ingestion pipeline]
    P --> R[Rasterize 200-300 DPI]
    R --> O[Tesseract OCR<br/>English + Hindi]
    O --> L[LLM structured extraction<br/>OpenAI-compatible API]
    L --> V[Verbatim validation<br/>deterministic]
    V --> K[Citation linking + threads]
    K --> D[(PostgreSQL<br/>register, provenance, threads)]
    P --> S[(S3-compatible object storage<br/>immutable originals + rasters)]
    D --> A
    S --> A
```

## Tech stack

| Layer | Choice |
|---|---|
| Frontend | React, TypeScript, Vite, plain CSS Grid (no component or table library) |
| Backend | Python 3.11, FastAPI, Pydantic (one model defines the HTTP contract *and* the LLM output schema) |
| Database | PostgreSQL: `int4range` chainages with GiST indexes, `pg_trgm` fuzzy reference matching, recursive CTEs for threads, JSONB for raw OCR, optional `pgvector` |
| OCR | Tesseract (English + Hindi), behind an `OcrProvider` interface (Document AI and fixture providers supported) |
| LLM | Any OpenAI-compatible endpoint (OpenAI, Gemini, OpenRouter) with strict structured outputs |
| Storage | S3-compatible object store, content-addressed by SHA-256 |
| Job queue | Postgres `SELECT … FOR UPDATE SKIP LOCKED` (no Redis or Celery) |
| Deploy | Docker on Render, Neon Postgres, Filebase object storage |
| Tests | pytest (ingestion, reprocessing, ownership, rate limits, concurrency, storage) |

## Design decisions worth knowing

- **Postgres is the single source of truth.** Object storage holds the immutable bytes; Postgres holds the metadata, evidence and relationships. No separate graph database: threads are connected components over citation edges, computed with recursive CTEs.
- **Retrieval is deterministic first.** Reference, date, chainage, clause and thread lookups are exact. Semantic search (`pgvector`) is specified in the schema as secondary and must never be presented as if it were deterministic. Embeddings are not wired into the demo build.
- **No LLM or network call inside the publish transaction.** Stages S6–S8 are fast, deterministic database operations in one transaction, so a run is either fully published or not at all.
- **Fix found in production:** concurrent uploads into one package deadlocked on a row lock during serial allocation. Replaced `SELECT … FOR UPDATE` with a single `UPDATE … RETURNING`, with a regression test (`backend/tests/test_serial_allocation_concurrency.py`).

## Run it locally

See [SETUP.md](SETUP.md). In short: Postgres, Tesseract with the Hindi pack and Poppler, then `uvicorn app.main:app` for the backend and `npm run dev` for the frontend. You supply your own LLM API key; no documents or credentials are included.

## Documentation

| File | Contents |
|---|---|
| [PRODUCT.md](PRODUCT.md) | Audience, jobs to be done, voice, constraints |
| [STACK.md](STACK.md) | Technology choices and the reasoning behind them |
| [PIPELINE.md](PIPELINE.md) | The nine-stage ingestion pipeline |
| [DATA_MODEL.md](DATA_MODEL.md) | Schema principles and tables |
| [DESIGN.md](DESIGN.md) | Visual direction for a dense evidentiary interface |
| [docs/deploy/RUNBOOK.md](docs/deploy/RUNBOOK.md) | Deployment record and incident notes |

## Status

Demo build on a small document set, running on free-tier infrastructure. Upload speed on the free Render instance is slow because OCR is CPU-bound (about 4 s per page on a 2-core machine at 200 DPI). The sample document in `docs/deploy/sample/` is fictional. This is a research aid and not legal advice.

## Author

Shaan Raza ([LinkedIn](https://www.linkedin.com/in/shaanraza/))
