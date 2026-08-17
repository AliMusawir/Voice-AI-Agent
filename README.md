# CareCloud Voice AI — Patient Registration System

A voice-based AI agent that registers patients over a real phone call, persists
their demographics, and exposes the data through a REST API and a dashboard.

**Live demo:**
- Phone number: `PLACEHOLDER — add after provisioning in Vapi`
- API base URL: `PLACEHOLDER — add after deploying to Railway`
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

### 2. Deploy the backend (Render, free tier — no credit card required)

1. Push this repo to GitHub (already done if you're reading this on GitHub).
2. On [render.com](https://render.com): New → Web Service → connect this
   GitHub repo. Render detects `render.yaml` and the `Dockerfile`
   automatically (Blueprint deploy).
3. No environment variables are required for the default SQLite setup.
4. Wait for the build to finish, then note the generated URL (e.g.
   `https://carecloud-voice-agent-api.onrender.com`) — this is your
   `API_BASE_URL`.
5. **Keep-alive (important):** Render's free tier sleeps after 15 minutes of
   inactivity, with a 30-60 second cold start on the next request. Since Vapi
   calls this API *mid-conversation*, a cold start would cause an awkward
   silence on a live call. Set up a free [UptimeRobot](https://uptimerobot.com)
   monitor pinging `API_BASE_URL/health` every 5-10 minutes to keep the
   instance warm before a review call.

   > **Trade-off note:** SQLite on Render's free tier disk is ephemeral across
   > redeploys (survives restarts, not rebuilds) — an accepted shortcut for
   > this assessment, same as noted in the spec's own examples. For durable
   > storage, attach a Render persistent disk (paid) or move to Render's free
   > Postgres tier and change `DATABASE_URL`.

   Alternative host: Railway also works with the included `railway.json`, but
   card requirements for its trial have been inconsistent — Render is the
   more reliably free path.

### 3. Voice agent (Vapi)

1. Create a free account at [vapi.ai](https://vapi.ai).
2. Create a new Assistant.
3. **System prompt:** paste the contents of `vapi/system_prompt.md` (the code
   block under "System Prompt") into the assistant's system message field.
4. **Model:** GPT-4o, using your own OpenAI API key entered directly in
   Vapi's assistant Model settings (Vapi stores/uses the key itself — it does
   not need to live in this repo's `.env`).
5. **Voice:** pick any Vapi-supported TTS voice.
6. **Tools:** open `vapi/tools.json`, replace every `API_BASE_URL` with your
   deployed Railway URL from step 2, then add each tool (`check_existing_patient`,
   `create_patient`, `update_patient`) in the Vapi assistant's Tools section.
7. **Phone number:** in Vapi, buy a number (small monthly cost, instant
   provisioning) and attach it to this assistant.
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

- Phone number provisioning and LLM API keys require a funded Vapi/OpenAI
  account — if unavailable at review time, that's a vendor/funding blocker,
  not a code blocker (see FAQ in the original assessment doc). The backend,
  API, dashboard, and tests are fully functional and independently verifiable
  without Vapi.
- SQLite on most free container hosts is not durable across *redeploys*
  (only across restarts) unless a persistent volume is attached.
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
