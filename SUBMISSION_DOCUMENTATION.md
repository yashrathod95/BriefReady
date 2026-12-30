# BriefReady — Hackathon Technical Documentation

## Project overview

BriefReady turns informal client messages into a structured, evidence-backed project brief. It is designed for work where requirements arrive in chat or email as a mix of concrete requests, preferences, deadlines, and unanswered questions. The application extracts candidate requirements, shows the client wording behind them, highlights uncertainty, and keeps subsequent replies attached to the existing brief.

### Problem statement

Project decisions can be difficult to track when they are scattered across informal messages. A team may lose the exact wording, mistake a vague preference for an agreed requirement, overlook unanswered questions, or replace an earlier decision without preserving its history. BriefReady gives the team a reviewable record that connects each requirement to its evidence and makes unresolved details visible.

## Target users and use cases

The intended users are freelancers, small studios, and project teams who turn client requests into scoped work. A typical example is a freelancer receiving a website request and needing to clarify pages, visual style, content ownership, launch dates, and acceptance criteria.

Core use cases include:

- Turn a pasted client message into a first-pass brief.
- Inspect the source quote for an extracted requirement and identify vague or missing details.
- Edit or propose requirements while keeping manual proposals distinct from client-approved statements.
- Merge a client reply into the existing brief while retaining earlier wording and recording changes.
- Track delivery of selected pages, features, and acceptance criteria separately from client approval.
- Export a brief and its available history as Markdown.

## Complete user workflow

1. Start the FastAPI service and the Vite development server, then open the frontend.
2. Paste a client message and choose **Generate Brief**. The backend extracts requirements with Gemini when configured; without an API key it uses a deliberately limited demo extractor for new briefs.
3. Review requirement cards, status labels, exact source quotes, clarification questions, and the original message with quote highlighting.
4. Edit an item or add a proposal. These user-authored changes are marked as drafts by the backend.
5. Paste a client reply and choose **Merge Reply**. Gemini extracts reply statements in the context of existing requirements; the backend validates evidence and decides whether each statement can update, confirm, or conflict with a requirement.
6. Review saved brief history, item evidence, and version changes. A reply is appended to the brief’s stored original text and is also recorded in the version history.
7. Optionally mark eligible work as delivered. This changes delivery state only; it does not confirm a requirement with the client.
8. Export the brief as a Markdown file, including requirements, quotes, open questions, delivery information, and version history.

## System architecture

The React client sends HTTP requests to a local FastAPI service. The backend validates request and response data with Pydantic, calls Gemini through Google’s `google-genai` SDK for extraction, applies deterministic validation and reconciliation rules, and stores briefs in SQLite. The backend creates Markdown exports from the current brief and stored versions.

```mermaid
flowchart LR
    U[User] -->|Paste message, reply, edits| F[React 19 + Vite frontend]
    F -->|HTTP / JSON| A[FastAPI backend]
    A -->|Structured extraction request| G[Google Gemini API]
    G -->|Structured candidate items| A
    A -->|Quote checks, status rules, reconciliation| R[Python rules and reconciliation]
    R -->|Briefs, items, evidence, versions| D[(SQLite database)]
    A -->|Brief and history responses| F
    A -->|Escaped Markdown export| F
```

The frontend is a single-page React application. `frontend/src/App.jsx` handles message entry, brief display, history selection, editing, delivery updates, and downloads. The FastAPI routes in `backend/main.py` expose brief creation, retrieval, editing, reply merge, delivery updates, deletion, and export. Persistence is implemented in `backend/database.py`, with schema migration support in `backend/migrate.py`.

## AI integration and evidence-grounded extraction

`backend/extractor.py` sends the client message to Gemini with a system instruction that treats the message as data, requests structured JSON, asks for exact verbatim quotes, and discourages invented requirements. For reply merges, the request also includes existing requirement IDs, categories, and values so the model can identify the target and state whether a reply states, agrees with, or replaces it.

Gemini output is treated as a proposal. Before initial requirements are stored, `backend/rules.py` checks whether each supplied quote occurs in the source text and downgrades unsupported confirmed items. It also downgrades quoted statements containing configured vague terms and preserves detected conflict quotes for clarification. During reply merge, `backend/reconcile.py` checks that a quote occurs in the reply and uses additional targeting, grounding, ambiguity, and vagueness checks before changing a requirement. A statement with no valid quote does not change the brief.

When `GEMINI_API_KEY` is unset, new brief creation uses a small demo extractor with limited phrase matching. Reply merging requires Gemini and returns an error if no key is available. The demo mode is not equivalent to live model extraction.

## Requirement classification

BriefReady uses three requirement labels:

- **CONFIRMED** — supported by client wording and not identified as vague or conflicting. For merged replies, confirmation also depends on the reply being attributable to the requirement and sufficiently grounded in the quoted wording.
- **DRAFT** — a candidate that needs review. Examples include an unsupported or vague extraction, a conflict, a manual edit/proposal, or a reply that cannot safely be tied to one existing requirement.
- **MISSING** — a checklist topic with no extracted requirement. The current gap checklist covers pages/features, launch date, content owner, definition of done, and visual style, and creates a default clarification question for missing topics.

The label describes the requirement’s status in relation to client evidence. It is independent from delivery tracking: a confirmed requirement can still be not started, and marking work delivered does not mean the client confirmed the requirement.

## Safe client reply reconciliation and version history

Reply processing is deliberately conservative. `backend/reconcile.py` requires a quote found in the reply, avoids applying generic approvals such as “yes” to an unspecified requirement, uses an explicit target ID when available, and avoids guessing when multiple requirements could match. It distinguishes replacement language from an additional requirement, checks for vague or hedged wording, and keeps conflicting new values as pending rather than silently overwriting the current value. A clearly grounded replacement can update the item while retaining the prior quote as superseded evidence.

Every meaningful change is recorded as field-level version data. Version entries include a snapshot, timestamp, summary, optional client reply, and a JSON list of changes with old/new values and their source. Repeating a no-op edit does not create another version entry. Database migrations are explicit; application startup does not automatically migrate an existing older database.

## Markdown export and delivery tracking

The export endpoint returns a Markdown document containing the original message, requirements and status, evidence quotes, clarification questions, selected delivery checklists, and version history. `backend/export.py` escapes inline Markdown-sensitive user text and fences original messages and client replies so message content does not become headings or active Markdown links in the export.

Delivery checkboxes are available for non-missing `pages_and_features` and `definition_of_done` items. Delivery state is stored independently of client confirmation. If the requirement value changes after being marked delivered, the backend resets its delivery state to not started because the changed work has not yet been delivered.

## Technical decisions and technology stack

| Area | Technology | Role |
|---|---|---|
| Frontend | React 19, Vite 8, JavaScript, CSS | Single-page interface and local development server/build |
| API | Python, FastAPI, Pydantic | HTTP endpoints and request/response validation |
| AI extraction | Google Gen AI Python SDK (`google-genai`), Gemini structured output | Candidate requirement and reply extraction |
| Verification | Python deterministic rules | Quote validation, vague-language checks, gap questions, and conservative reconciliation |
| Persistence | SQLite | Local briefs, requirements, evidence, delivery status, and version history |
| Export | Python Markdown generation | Downloadable brief and change history |
| Tests | Python `unittest`, local HTTP stand-in for Gemini SDK tests | Rule, API, reconciliation, migration, export, and SDK failure-path coverage |

SQLite keeps setup simple for a local hackathon prototype. Deterministic checks around the model make the extracted brief inspectable and provide a safe path when evidence is absent or ambiguous. The application is intended for local development and is not configured as a hosted multi-user service.

## Testing and verification results

The recorded workspace verification reports **62 backend tests passed** and a **successful frontend production build**. The backend suite covers deterministic rules, API and reconciliation behavior, migrations, Markdown export, and Google SDK HTTP behavior against a local stand-in server. These automated tests do not call Google’s live Gemini service and do not establish live provider availability.

Separately, the saved local **Brief #10** provides application-level evidence of successful structured extraction and reconciliation. Its initial bakery website request includes a menu/contact page, a vague style preference, and a vague launch timing. The saved brief shows the page requirement as confirmed and the visual style and launch date as drafts. A subsequent client reply adds a specific minimalist palette, a launch date of 15 February 2027, and a content/photos handoff date. The stored merged result shows those three reply-derived requirements as confirmed and retains the prior values and quotes in version change records. The reply and changes are present in the brief’s saved version history.

The Markdown export for Brief #10 was rendered from the saved brief and version records; content checks confirmed the revised launch date, style, client reply, and version history were present. The database does not persist a Gemini provider/mode marker for each saved brief, so the stored record alone cannot independently prove which extraction provider produced it. This live application evidence is distinct from the automated test suite.

A live Gemini smoke test (create and reply merge) passed on 30 December 2026. The script, `backend/smoke_gemini.py`, uses a throwaway database. Live calls still depend on provider availability, quota and access.

## Three improvements demonstrated in Round 2

The current source demonstrates these three improvements over a basic one-shot extraction flow:

1. **Evidence-backed review:** requirements show source quotes, vague or missing information is surfaced as draft/missing, and the original message can highlight the selected quote.
2. **Reply reconciliation with history:** replies are merged into existing requirements using evidence and ambiguity checks; changes, prior quotes, and client replies remain in version history.
3. **Delivery tracking and export:** eligible work can be checked off separately from client confirmation, and the brief plus its change history can be exported as Markdown.

These are descriptions of implemented behavior in the current codebase, not claims about user feedback or measured outcomes.

## Future improvements planned for Round 3

No confirmed Round 3 plan was present in the repository materials reviewed. To avoid presenting suggestions as team commitments, complete this section with the team’s agreed priorities:

- **Authentication and rate limiting** (owner: team). Outcome: protect saved briefs and the API before any public deployment.
- **Better reply matching** (owner: team). Outcome: handle paraphrased and mixed-language replies more reliably.
- **Deployment with multi-user storage** (owner: team). Outcome: let several users work with their own briefs online.

Known limitations that may inform planning include authentication, more reliable handling of paraphrases and mixed-language replies, and additional controls for ambiguous requirements. These are possible directions, not confirmed Round 3 commitments.

## Known limitations

- Gemini calls can fail, including intermittent provider 503 errors, quota/access failures, or timeouts. The demo extractor only supports a narrow set of phrases and does not replace Gemini.
- There is no authentication or rate limiting. The unauthenticated API must not be exposed publicly.
- Reply matching uses deterministic word grounding and can miss paraphrases or mixed-language equivalences; some valid replies can remain drafts or be treated as conflicts.
- Extraction is fallible. A quote can be present while the interpretation is still wrong, so users need to review the brief.
- The gap checklist is a fixed set of common topics, not a complete project-specific scope model.
- SQLite is local single-file storage and is not configured for concurrent multi-user hosting.
- The UI does not provide deletion controls for individual requirements, and deleting a whole brief has no confirmation step.
- Reopening a brief places the accumulated text, including replies, in the message editor. Generating a new brief from that text can create a duplicate and is subject to the API’s message-length limit.
- Existing database migrations are not automatic. Review and run the migration tool deliberately; it supports a dry run on a copy and creates a backup when applying a migration.

## Security and data handling

Client messages and replies may contain confidential project information. In live Gemini mode, message text is sent by the backend to Google’s Gemini API for extraction. The API key is read by the backend from `backend/.env` or the process environment; it must not be put in frontend environment variables. The repository’s `.env.example` is a blank template, not a credential file.

Briefs are stored locally in `backend/briefready.db` by default. The repository ignore rules exclude local environment files, database files, SQLite sidecars, backups, virtual environments, and generated frontend output. Keep actual client messages and database files out of source control. Since the API has no authentication and local CORS settings only target the Vite development origin, run it only in a trusted local development environment and do not expose it to the public internet.

Markdown export includes the original client message, replies, and history. Treat downloaded exports as sensitive client records and share them only with intended recipients.

## Individual contributions

Individual contribution details were not available in the repository materials. Fill in verified team information before submission:

| Contributor | Confirmed contribution |
|---|---|
| `[Contributor name]` | `[Describe verified work completed; include implementation, design, testing, or presentation as applicable.]` |

Add or remove rows to match the actual team. Do not attribute work until the contributor and contribution have been confirmed.
