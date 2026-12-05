# TIRZAH backend

Python 3.11 or newer. This machine uses 3.13. The API, the session machine, and the tables live here. The website and the bot call this process. They do not keep their own copy of a session.

## Run

From PowerShell:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --no-cache-dir -r requirements.txt
copy .env.example .env
uvicorn app.main:app --port 8000 --no-access-log
```

`GET /health` and `GET /api/health` return `{"ok": true, "service": "tirzah"}`.

Leave `--no-access-log` on so a request line cannot keep a pasted link.

Tests:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pytest
```

## Fictional facilities

Twelve desks, one for the demo database. Every name contains FICTIONAL. The two legal-aid rows are `potential_partner`. Coordinates sit in an Addis Ababa sub-city and are not a real gate. Do not send someone to these pins.

```powershell
cd backend
.\.venv\Scripts\python.exe -m scripts.seed_facilities
```

## Retention

The API process deletes detection rows past `retention_deadline`, referrals past `expires_at`, and sessions past `expires_at`, then repeats after `RETENTION_INTERVAL_SECONDS`.

One pass, for Task Scheduler or cron:

```powershell
cd backend
.\.venv\Scripts\python.exe -m scripts.run_retention
```

The job prints counts. It does not print the rows.

## Reviewed wording

Medical, legal, Shield, scam, and helper text lives in `content/am` and `content/en`, one file per topic. Startup loads those files into the `reviewed_content` table. `GET /api/content/{topic}?lang=am` returns the wording, the status, and the reviewer role. Draft rows include `"draft": true`. The website, USSD, SMS, and Telegram show **Draft, not yet reviewed** (Amharic: ረቂቅ፣ ገና አልተገመገመም) while that flag is set.

Every file is still a draft. Legal cards end with “This is general information, not legal advice.” They do not name a law, an article, or a penalty. `safeguarding_minor` is a placeholder and is not offered as advice.

## What is stored

Sessions hold a language, a step, and catalogue codes. A referral holds the categories a person selected. A detection row holds indicator names and a deadline. Staff rows hold a phone hash and a PIN hash. Consent and bot preferences use a random id, not a Telegram user id and not a phone number. Dignity rows hold a campus, a pickup point, a code, and a count.

There is no column for a survivor's name, phone number, message, link, image, or precise location.

## AI assistant (`POST /api/chat`)

`POST /api/chat` uses `services/grok_chat.py` to call `https://api.x.ai/v1/responses` with `store=false`, keeping `XAI_API_KEY` exclusively on the backend. Messages are redacted (`redact` + `@handle` scrubbing) and kept only in volatile process memory (capped at 6 turns and 15 minutes idle, or cleared on `DELETE /api/chat/{conversation_id}`).

Configure in `backend/.env` (or shell):
- `XAI_API_KEY` (required for live replies; returns `503 assistant_unavailable` when unset)
- `XAI_MODEL` (defaults to `grok-4.7`)
- `XAI_BASE_URL` (defaults to `https://api.x.ai/v1`)
- `XAI_TIMEOUT_SECONDS` (defaults to `20`)

## AI guide

The guide can route a sentence onto an existing pathway, or answer from reviewed passages. Danger, self-harm, and a possible minor are decided before any model call. USSD and SMS stay on menus and keywords. If `TIRZAH_LLM_API_KEY` is empty, or the reply fails a check, the person sees the ordinary menu.

Using a real external AI provider needs a privacy and data-processing review before any real user's words are handled. The demo uses fictional messages only. Score the fictional set with:

```powershell
cd backend
.\.venv\Scripts\python.exe -m scripts.eval_guide
```
