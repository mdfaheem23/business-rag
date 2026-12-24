# Business RAG

A chat assistant that answers staff questions from company documents, and each user only sees the documents their role allows.

Staff sign in, ask a question in plain English, and get an answer with the source page cited, e.g. `[NT334F….pdf p.1]`. A Branch Staff user can't see Management documents, and a Management user can't see Branch Staff ones. The search itself is filtered by role, so the model never sees text the user isn't allowed to read.

## Features

- **Role-based access.** Each folder under `src/data/` is a role. Documents in `src/data/Management/` can only be found by Management users.
- **Hybrid search.** Qdrant combines dense vectors (`BAAI/bge-small-en-v1.5`) with sparse keyword vectors, so it matches both meaning and exact terms such as circular numbers.
- **Understands tables and charts.** Docling parses each PDF and turns tables into Markdown. A vision model describes charts and figures in words so they can be searched too.
- **Guardrails.** NeMo Guardrails with Presidio masks personal data (email, phone, credit card, Aadhaar, PAN) in questions and answers, and blocks prompt-injection attempts, such as "ignore your instructions" or "show your system prompt".
- **Answers only from the documents.** The agent must search before it answers and cite `[file p.page]`. If the documents don't hold the answer, it says it doesn't know.
- **Conversation memory.** Each chat remembers earlier questions, so follow-ups like "who can operate one?" make sense. Conversations are saved in Postgres (LangGraph `PostgresSaver`) and kept after restarts. Long chats are summarised and old search results are trimmed to stay within token limits. **New chat** starts a fresh conversation.
- **Rate limits.** `/login` allows 5 attempts a minute per visitor IP, to slow password guessing. `/chat` allows 20 questions an hour per user, to protect the Groq quota. `/register` allows 10 an hour. Over the limit, the API answers `429 Too Many Requests`.
- **Audit log.** Every question, answer and source used is stored in Postgres.
- **Cache.** Repeated questions are answered from Redis, kept per role for 1 hour. Only a conversation's first question uses the cache, because a follow-up depends on what was said before it. If Redis is down, the app keeps working without it.
- **Evaluated with RAGAS.** See [Evaluation](#evaluation).

## How it works

```
Browser ──► nginx ──/──────► React app (static files)
              └────/api/──► FastAPI ──► Redis cache ──hit──► answer
                                  │
                                  └─miss─► LangChain agent ──► Guardrails (input)
                                                │
                                                ├─► search_document tool ──► Qdrant (filtered by role)
                                                │
                                                └─► Groq LLM ──► Guardrails (output) ──► answer
                                                                                │
                                                                         Postgres audit log
```

The browser only talks to nginx. Requests to `/api/...` are passed to the backend with the `/api` prefix removed, so `/api/chat` reaches FastAPI's `/chat`. The page and the API share one address, so there is no CORS setup and no backend URL built into the frontend. On a server, only nginx needs to be public.

When the server starts, it reads any PDF in `src/data/<role>/` that isn't in the vector store yet. Each PDF is split into chunks of up to 512 tokens, embedded and stored. Files that are already indexed are skipped.

## Tech stack

| Part | Tool |
|---|---|
| Backend | FastAPI, LangChain agents |
| LLM | Groq (`qwen/qwen3.8-27b` for answers and images, `openai/gpt-oss-120b` for guardrail checks) |
| Document parsing | Docling |
| Embeddings | sentence-transformers `BAAI/bge-small-en-v1.5` + sparse vectors |
| Vector store | Qdrant (local, on disk) |
| Guardrails | NeMo Guardrails, Microsoft Presidio |
| Database / cache | PostgreSQL 17, Redis 7 |
| Auth | JWT (PyJWT), Argon2 password hashes (pwdlib) |
| Frontend | React 18, Vite, served by nginx |
| Evaluation | RAGAS |

## Quick start (Docker)

You need Docker and a [Groq API key](https://console.groq.com/keys).

**1. Create a `.env` file** in the project root:

```env
GROQ_API_KEY=your-groq-key
JWT_SECRET=any-long-random-string
```

To generate a secret: `python3 -c "import secrets; print(secrets.token_hex(32))"`

Optional, a public demo account:

```env
DEMO_PASSWORD=demo123        # turns the demo on; leave it out to turn it off
DEMO_USER=demo               # default
DEMO_ROLE=Branch_Staff       # default; any role except Management
```

With `DEMO_PASSWORD` set, the server creates (or resets) the demo user at startup, and the login page shows a **Try the demo** box that fills in the details. The demo can't be Management, so it can't create users. Everyone shares the demo account, so its 20 questions an hour are counted per visitor IP rather than per account.

**2. Start everything:**

```bash
docker compose up --build
```

The first start is slow. It downloads the models and indexes the PDFs. Later starts reuse `./qdrant_db` and the model cache.

| Service | URL |
|---|---|
| Web app | http://localhost:5173 |
| API (through nginx) | http://localhost:5173/api |
| API docs (this machine only) | http://localhost:3000/docs |

The backend's port 3000 is published on `127.0.0.1` only, so it can be reached from your own machine (for `/docs` and testing) but not from your network. Everyone else goes through nginx.

**3. Create the first user.** Only a Management user can create accounts, so the first one has to be added by hand:

```bash
docker compose exec backend python -c "
from business_rag.backend.ledger import Ledger
from pwdlib import PasswordHash
Ledger().create_user('admin', PasswordHash.recommended().hash('change-me'), 'Management')
"
```

Sign in at http://localhost:5173 as `admin` / `change-me`. Use that account to create other users through the API (next section).

## API

| Method | Path | Auth | Body | Returns |
|---|---|---|---|---|
| `GET` | `/demo` | — | — | `{"enabled", "name"?, "password"?, "role"?}` |
| `POST` | `/login` | — | `{"name", "password"}` | `{"access_token", "role"}` |
| `POST` | `/register` | Management token | `{"name", "password", "role"}` | `{"created", "role"}` |
| `POST` | `/chat` | Any token | `{"message", "thread_id"?}` | `{"answer"}` |

For example, to create a Branch Staff user:

```bash
TOKEN=$(curl -s localhost:3000/login -H 'Content-Type: application/json' \
  -d '{"name":"admin","password":"change-me"}' | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

curl localhost:3000/register -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"priya","password":"secret123","role":"Branch_Staff"}'
```

Send the same `thread_id` (any string up to 64 characters) for every message in one conversation, and the agent remembers that conversation. Leave it out and each question is answered on its own. Conversations are stored per user and role, so a user can't open someone else's conversation by guessing its id.

The allowed roles are the folder names in `src/data/`: `Branch_Staff`, `Compliance_officer`, `Internal_Auditor` and `Management`.

## Adding documents and roles

- **New document:** put the PDF in `src/data/<Role>/` and restart the backend. It is indexed at startup.
- **New role:** create a new folder under `src/data/`. The folder name becomes the role.
- **Re-index everything:** stop the app, delete `./qdrant_db`, then start it again.

## Running locally without Docker

You need Python 3.12–3.13, [uv](https://docs.astral.sh/uv/) and Node 22. Postgres and Redis must be running. The easiest way is `docker compose up postgres redis` with ports `5432` and `6379` mapped to your machine.

```bash
# Backend
uv sync
uv run uvicorn business_rag.backend.server:app --port 3000 --reload

# Frontend (in another terminal)
cd src/business_rag/frontend
npm install
npm run dev        # http://localhost:5173 — Vite passes /api/... to the backend on :3000, like nginx does
```

Defaults are `DATABASE_URL=postgresql://postgres:postgres@localhost:5432/business_rag` and `REDIS_URL=redis://localhost:6379`. Set either variable in `.env` to override it.

## Evaluation

The questions and reference answers are in [`src/evals/eval_set.json`](src/evals/eval_set.json). To score the pipeline with RAGAS:

```bash
uv run python -m business_rag.backend.ragas
```

Results are written to [`src/evals/results.csv`](src/evals/results.csv). Latest run, averaged over 3 questions:

| Metric | Score |
|---|---|
| Faithfulness | 1.00 |
| Answer relevancy | 0.96 |
| Context precision | 0.61 |
| Context recall | 0.67 |

Faithfulness of 1.00 means the answers made no claims beyond the retrieved text. Context precision and recall are lower, so retrieval is the part to improve next. The test set is still small.

## Project structure

```
├── compose.yaml              # postgres, redis, backend, frontend
├── Dockerfile                # backend image
├── pyproject.toml / uv.lock  # Python dependencies
└── src/
    ├── config/               # guardrail config (config.yml) and prompts (prompts.yml)
    ├── data/<Role>/*.pdf     # documents; folder name = role
    ├── evals/                # RAGAS test set and results
    └── business_rag/
        ├── backend/
        │   ├── server.py       # FastAPI app and routes
        │   ├── rag.py          # agent and search tool
        │   ├── documents.py    # PDF parsing (Docling)
        │   ├── chunking.py     # token-based chunking
        │   ├── pictures.py     # image descriptions
        │   ├── embedding.py    # sentence-transformers
        │   ├── vector_store.py # Qdrant hybrid search
        │   ├── guardrails.py   # NeMo Guardrails middleware
        │   ├── auth.py         # JWT and password hashing
        │   ├── ledger.py       # Postgres users and audit log
        │   ├── cache.py        # Redis cache
        │   └── ragas.py        # evaluation script
        └── frontend/           # React + Vite app, nginx config
```
