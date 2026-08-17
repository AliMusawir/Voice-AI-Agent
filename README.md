# CareCloud Voice AI — Patient Registration System

A voice-based AI agent that registers patients over a real phone call, persists
their demographics, and exposes the data through a REST API and a dashboard.

**Live demo:**
- Phone number: `PLACEHOLDER — add after provisioning in Vapi`
- API base URL: `PLACEHOLDER — add your ngrok HTTPS URL here (see Setup step 2). Changes if the tunnel restarts — update before submitting.`
- Dashboard: `PLACEHOLDER-API-URL/dashboard`

---

## Architecture

```
Caller (phone)
     │
     ▼
Vapi (telephony + STT/TTS + LLM orchestration)
     │  tool calls (HTTPS)
     ▼
FastAPI backend  ──►  SQLite (patients.db)
     │
     ▼
REST API (same service) ──► Dashboard (server-rendered HTML)
```

- **Telephony + Voice AI: Vapi.** Vapi owns the phone number, speech-to-text,
  text-to-speech, and turn-taking. It calls out to our REST API as "tools"
  mid-conversation (`check_existing_patient`, `create_patient`,
  `update_patient`). This is the fastest correct path in a 3-hour window — see
  Trade-offs below.
- **LLM:** configured inside Vapi (GPT-4o or Claude — either works; the system
  prompt in `vapi/system_prompt.md` isn't provider-specific).
- **Backend: FastAPI (Python).** Owns all validation, persistence, and the REST
  API. The voice agent is a *client* of this API, not a separate source of
  truth — this keeps "telephony vs. LLM logic vs. data layer" cleanly
  separated, per the evaluation criteria.
- **Database: SQLite** via SQLAlchemy ORM. File-based, survives restarts,
  zero infra. Because we use the ORM rather than raw SQL, swapping
  `DATABASE_URL` to a Postgres connection string is the only change needed to
  move to Postgres later.
- **Dashboard:** a single server-rendered HTML route (`/dashboard`), no
  frontend build step — appropriate for the scope.

---

## Repo layout

```
app/
  main.py              FastAPI app, error handlers, seed data, dashboard
  database.py          SQLAlchemy engine/session setup
  schemas.py           Pydantic request/response models + all validation rules
  models/patient.py    SQLAlchemy Patient table
  routers/
    patients.py        CRUD endpoints (GET/POST/PUT/DELETE /patients)
    vapi_webhook.py     Optional: receives Vapi end-of-call transcripts
vapi/
  system_prompt.md     The voice agent's system prompt + design rationale
  tools.json           Vapi tool/function definitions wired to the API
tests/
  test_api.py          11 integration tests covering CRUD, validation, persistence
Dockerfile
railway.json
requirements.txt
.env.example
```

---

## Setup

### 1. Backend (works standalone, no Vapi account needed to test the API)

```bash
python -m venv venv && source venv/bin/activate   # or venv\Scripts\activate on Windows
pip install -r requirements.txt
cp .env.example .env   # defaults work as-is for local SQLite
uvicorn app.main:app --reload
```

- API: http://localhost:8000
- Interactive docs (auto-generated): http://localhost:8000/docs
- Dashboard: http://localhost:8000/dashboard

The database seeds two demo patients (Jane Doe, Carlos Martinez) on first run
so `/patients` and the dashboard aren't empty.

Run tests:
```bash
pytest tests/ -v
```

### 2. Expose it publicly with ngrok (free, no credit card, no cloud account needed)

ngrok is explicitly listed as a supported hosting option in the assessment
spec itself ("ngrok for local dev"), so this isn't a fallback — it's a first-class
choice here, and it avoids every card-verification prompt that Render/Railway
have been throwing lately.

1. Install ngrok: https://ngrok.com/download (free signup, no card required)
2. Authenticate once: `ngrok config add-authtoken YOUR_TOKEN` (token is on your
   ngrok dashboard after signup)
3. With the backend running locally (`uvicorn app.main:app --reload`, default
   port 8000), open a second terminal and run:
   ```bash
   ngrok http 8000
   ```
4. ngrok prints a public HTTPS URL like `https://a1b2-c3d4.ngrok-free.app` —
   this is your `API_BASE_URL`. Use it in `vapi/tools.json` and when you
   submit the assessment.

   > **Trade-off note:** on ngrok's free plan, this URL changes every time you
   > restart the tunnel, and the tunnel only stays up while your machine and
   > the `ngrok http` process are running. For review, keep both the
   > `uvicorn` server and the `ngrok http` tunnel running, and re-paste the
   > URL into Vapi's tool config if it ever changes between sessions. This is
   > an accepted trade-off per the assessment's own guidance on "ngrok over
   > cloud deploy" as a legitimate shortcut.

   *(Optional, if you later want a persistent cloud deploy instead: `Dockerfile`,
   `render.yaml`, and `railway.json` are still included in this repo and work
   out of the box on either platform — swap this step for their dashboard's
   "connect GitHub repo" flow.)*

### 3. Voice agent (Vapi)

1. Create a free account at [vapi.ai](https://vapi.ai).
2. Create a new Assistant.
3. **System prompt:** paste the contents of `vapi/system_prompt.md` (the code
   block under "System Prompt") into the assistant's system message field.
4. **Model:** GPT-4o, using your own OpenAI API key entered directly in
   Vapi's assistant Model settings (Vapi stores/uses the key itself — it does
   not need to live in this repo's `.env`).
5. **Voice:** pick any Vapi-supported TTS voice.
6. **Tools (use the API script, not the dashboard form):**
   ```bash
   export VAPI_API_KEY=your_key_from_the_vapi_dashboard
   python vapi/setup_vapi_tools.py https://your-ngrok-url.ngrok-free.dev
   ```
   This creates all three tools (`check_existing_patient`, `create_patient`,
   `update_patient`) directly via Vapi's API and prints their IDs.

   > **Why the script instead of pasting into the dashboard form:** the
   > dashboard's tool-creation form has been seen rejecting valid HTTPS URLs
   > with a "must be a valid URL" error (likely a UI bug concatenating a
   > protocol prefix onto a pasted value). More importantly, ngrok's free
   > tier shows an interstitial warning page to *all* traffic — including
   > Vapi's server-to-server tool calls — unless the request includes an
   > `ngrok-skip-browser-warning` header. The simple dashboard form doesn't
   > expose a custom-headers field; the API does, and `vapi/tools.json`
   > already includes that header on every tool. If you deploy to a real
   > host later instead of ngrok, that header is harmless to leave in.

   After running the script, go to your Assistant in the Vapi dashboard →
   Tools → Add Existing Tool, and attach the three tool IDs it printed.
7. **Phone number:** in Vapi, claim one of your free US numbers and attach it
   to this assistant.
8. *(Optional, bonus)* Set the assistant's **Server URL** to
   `API_BASE_URL/vapi/webhook` to receive end-of-call transcripts.

Once steps 1-7 are done, calling the number should produce the full flow
described in the assessment: greeting → conversational collection → 
confirmation → save → goodbye — and a second call should recognize a
returning caller by phone number.

---

## API Reference

All responses use the envelope `{ "data": ..., "error": ... }`.

| Method | Endpoint | Description |
|---|---|---|
| GET | `/patients` | List patients. Filters: `?last_name=`, `?date_of_birth=`, `?phone_number=` |
| GET | `/patients/{id}` | Get one patient by UUID |
| POST | `/patients` | Create a patient (409 if phone number already exists) |
| PUT | `/patients/{id}` | Partial update |
| DELETE | `/patients/{id}` | Soft-delete (sets `deleted_at`, does not hard-delete) |
| GET | `/dashboard` | HTML view of all active patients |
| GET | `/health` | Liveness check |
| POST | `/vapi/webhook` | Receives Vapi end-of-call reports (optional) |

Status codes: `200` OK, `201` Created, `404` Not Found, `409` Conflict
(duplicate phone), `422` Validation Error, `500` Server Error — all still
returned in the `{ data, error }` envelope, including errors.

---

## Design decisions & trade-offs

- **Vapi over raw Twilio + Deepgram + ElevenLabs**: the assessment explicitly
  flags this as the fastest correct path, and it keeps the codebase focused on
  the parts actually being evaluated — data model, API, prompt design — rather
  than reimplementing STT/TTS plumbing.
- **SQLite over Postgres**: zero setup, file survives process restarts,
  trivially swappable later via `DATABASE_URL` since everything goes through
  SQLAlchemy's ORM rather than raw queries.
- **Soft delete via `deleted_at`** rather than hard delete, per spec — patient
  history is preserved, and all list/get queries filter it out transparently.
- **Duplicate detection by phone number** at the API layer (not just the
  prompt): `POST /patients` returns `409` if the phone number already exists,
  and the returned error message includes the existing `patient_id` so the
  voice agent (or any client) can immediately follow up with a `PUT`. This
  makes the bonus duplicate-detection behavior enforceable at the data layer,
  not just something the LLM might forget to check.
- **Validation lives server-side in Pydantic**, not just in the voice prompt —
  per the explicit "do not rely solely on the voice agent for validation"
  requirement. The prompt does its own light validation purely for
  conversational UX (re-prompting immediately instead of waiting for an API
  round-trip to fail).
- **No transcript column in the schema**: `vapi/routers/vapi_webhook.py`
  receives and logs full call transcripts but doesn't persist them to a new
  table, to keep the schema scoped to the demographic fields the spec asks
  for. See Next Steps.

## Known limitations

- Phone number and LLM are provided free (Vapi's no-card trial + a
  personal OpenAI key), so no funding blocker applies here. If Vapi's free
  tier terms change before review, that would be a documented vendor
  blocker, not a code blocker (see FAQ in the original assessment doc).
- **Hosting is via ngrok**, an option the assessment explicitly lists
  ("ngrok for local dev" / "ngrok over cloud deploy" as a named example
  shortcut). This means the API is only reachable while the local server and
  the `ngrok http` tunnel are both running, and the public URL can change if
  the tunnel restarts. `Dockerfile`, `render.yaml`, and `railway.json` are
  included and tested if a persistent cloud deploy is preferred instead.
- No auth/rate-limiting on the REST API — acceptable for this assessment's
  scope per the explicit "no HIPAA compliance needed" FAQ answer, but would be
  required before handling real PHI.
- `emergency_contact_phone` and `phone_number` are stored as bare 10-digit
  strings (no formatting) — kept simple for matching/lookup; format at the
  presentation layer if needed.

## Next steps (if continuing past the 3-hour scope)

- Add a `call_transcripts` table (FK to `patient_id`) and persist the Vapi
  webhook payload instead of only logging it.
- Add appointment scheduling as a follow-up tool call after successful
  registration (mock slots table).
- Add basic API-key auth on the REST endpoints (Vapi tool calls would send a
  shared secret header).
- Move SQLite to a Railway Postgres plugin for redeploy-safe persistence.
