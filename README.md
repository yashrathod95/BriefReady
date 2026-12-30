# BriefReady

BriefReady turns informal client messages into a structured, traceable project brief. It is a hackathon prototype for freelancers, small studios, and project teams who need to turn client requests and follow-up replies into clear requirements.

## The problem

Project details often arrive in chat or email as a mix of concrete requests, vague preferences, deadlines, and missing information. Teams can lose the original wording, miss open questions, or overwrite earlier decisions when a client sends an update.

## What BriefReady does

- Extracts requirements into categories such as pages and features, launch date, content ownership, definition of done, and visual style.
- Shows the client quote behind each extracted requirement.
- Marks requirements as **CONFIRMED**, **DRAFT**, or **MISSING**, and flags vague or conflicting statements for clarification.
- Merges client replies into an existing brief while keeping a version history of changes and evidence.
- Allows manual edits and exports a brief with its change history as Markdown.
- Stores briefs locally in SQLite.

## Application workflow

1. Paste a client message and generate a brief.
2. Review requirements, source quotes, missing details, and clarification questions.
3. Edit a requirement or paste a client reply to update the brief.
4. Review the version history and export the brief as Markdown.

## Technology and architecture

- **Frontend:** React 19, Vite 8, and browser `fetch` calls.
- **Backend:** Python, FastAPI, Pydantic, and SQLite.
- **AI extraction:** Google Gen AI Python SDK (`google-genai`) using Gemini structured output.
- **Verification and reconciliation:** Python rules verify quoted evidence, detect vague wording, and apply changes to existing requirements.

The browser calls the FastAPI service. The backend sends messages and replies to Gemini for extraction, then validates and stores the results in SQLite. The API and SQLite database are intended for local development; this prototype has no authentication and should not be exposed publicly.

## Gemini and AI disclosure

BriefReady uses Gemini to extract structured requirements from client messages and replies. Those texts are sent from the backend to Google’s Gemini API. The API key stays on the backend and must not be placed in frontend environment variables. Deterministic application rules check source quotes, ambiguity, and reconciliation after extraction; the model’s output is not treated as automatically correct.

Set `GEMINI_API_KEY` in `backend/.env` for live extraction. Without a key, creating a new brief uses a deliberately limited demo extractor. Reply merging requires Gemini. Gemini availability can vary: live requests during release verification returned provider `503 UNAVAILABLE` errors, so live end-to-end extraction is not guaranteed by the local test suite.

## Requirements

- Python 3.12 or newer (the current workspace verification used Python 3.14.8).
- Node.js with npm (the current workspace verification used Node 24.21.0 and npm 11.19.0).
- A Gemini API key for live AI extraction.

## Install and run locally

From the project root, create a Python environment and install the pinned backend dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements-lock.txt
```

Copy the backend environment template and add your own Gemini API key to `backend/.env`:

```bash
cp backend/.env.example backend/.env
```

The template contains:

```dotenv
GEMINI_API_KEY=
GEMINI_MODEL=gemini-3.5-flash-lite
```

Start the backend from the project root. The default API port below is `8001`:

```bash
uvicorn backend.main:app --reload --port 8001
```

In a second terminal, install the frontend dependencies and start Vite:

```bash
cd frontend
npm ci
npm run dev
```

Open <http://localhost:5173>. The frontend defaults to `http://127.0.0.1:8001` for the API. If the backend uses another port, create `frontend/.env.local` and set `VITE_API_BASE_URL` to that local API URL, for example:

```dotenv
VITE_API_BASE_URL=http://127.0.0.1:8002
```

`frontend/.env.local` is ignored by Git. Other supported backend settings are `GEMINI_TIMEOUT_MS` (request timeout in milliseconds; default `60000`) and `BRIEFREADY_DB` (database path). Set `BRIEFREADY_DB` in the process environment before starting the backend when using a non-default database path.

## Testing

Run the complete backend suite from the project root:

```bash
python -m unittest discover -s backend/tests -t .
```

Build the frontend:

```bash
cd frontend
npm run build
```

The backend suite includes deterministic rule tests, API/reconciliation tests, migration and export tests, plus Google SDK HTTP behavior tests against a local stand-in server. These tests do not call Google or prove live Gemini availability.

**Latest workspace verification:** 39 backend tests passed; the frontend production build passed. Live Gemini requests returned provider 503 errors during verification.

## Data and migrations

The default database is `backend/briefready.db`. Database files, SQLite sidecars, and migration backups are excluded from Git. Existing database migration is not automatic on application startup. Review the migration tool before use; its default command runs a dry run on a temporary copy, and `--apply` migrates the selected database after creating a backup.

## Known limitations

- No authentication, rate limiting, or production deployment configuration.
- CORS allows only the local Vite development origins by default.
- Live Gemini requests can fail due to provider availability, quota, or access; the demo fallback is narrow and does not replace AI extraction.
- Extracted categories and interpretations can be wrong even when a quote is present. Review the brief and resolve Draft items.
- Reply matching can miss paraphrases and mixed-language equivalences.
- Brief and reply request lengths are limited by the API schemas.
- SQLite is local single-file storage and is not configured for multi-user hosting.

## Security notes

- Never commit `backend/.env`, frontend local environment files, API keys, customer messages, SQLite data, or database backups.
- Keep Gemini calls on the backend. Do not expose the unauthenticated API to the public internet.
- Before publishing, review the files selected for the repository and make sure no real client data or credentials are included.
