# TIRZAH

Survivor-centred navigator for the first hours after gender-based violence. Demo for 5 December. Slogan: **The right help, in the first hours.** Pillars: Protection, Justice, Recovery.

Amharic is the default. English is the second language. There are no accounts. The website, Telegram bot, USSD simulator, and SMS simulator all use one FastAPI service and one session state machine.

This build is a fictional prototype. It is not a helpline, not a clinic, and not a law office. Short lines live in `shared/content/items.json`. Longer medical, legal, Shield, scam, and helper templates live in `backend/content/am` and `backend/content/en`. All of them are drafts and are shown with a draft banner.

## Run the demo

The code targets Python 3.11 or newer. This machine has 3.13, which is what the commands below use.

From PowerShell, in two terminals:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --port 8000 --no-access-log
```

```powershell
cd frontend
npm install
npm run dev
```

Open http://127.0.0.1:5173. Optional setup is in `backend/README.md`: copy `backend/.env.example` to `backend/.env`, seed twelve fictional Addis Ababa desks with `python -m scripts.seed_facilities`, and run one retention pass with `python -m scripts.run_retention`. The API also repeats that purge on a timer. Tests:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pytest
```

The access log is off so a request line cannot keep a pasted link.

## Talk to TIRZAH (Grok AI Assistant)

The `/assistant` chat endpoint (`POST /api/chat`) calls the xAI Responses API (`https://api.x.ai/v1/responses`) with `store=false` and scrubs common personal identifiers (emails, URLs, phone numbers, `@handles`) before forwarding bounded, volatile conversation turns. Chat messages are never saved to the database by default.

Set `XAI_API_KEY` exclusively on the backend before starting `uvicorn` (either in `backend/.env` copied from `backend/.env.example`, or in your shell):

```powershell
$env:XAI_API_KEY = "your-xai-api-key"
$env:XAI_MODEL = "grok-4.7"
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000 --no-access-log
```

If `XAI_API_KEY` is omitted, `POST /api/chat` returns `503` and the frontend displays a friendly fallback notice pointing users to the support guides and **Get Help Now**.

## Telegram

The bot is optional. The same Digital Guardian steps are on the website.

```powershell
$env:TELEGRAM_BOT_TOKEN = "your-token"
cd backend
.\.venv\Scripts\python.exe -m app.telegram_bot
```

`/exit` deletes the session stored by this service. It does not erase Telegram chat history. A chat id is kept only in the bot process memory so a random session can be found. It is not written to the database. Photos and files are refused and are not downloaded.

## What a session is allowed to hold

A session holds a language, a step, and catalogue codes such as `sextortion` or `addis_ababa`. A referral slip holds those selected codes, a random code, and an expiry. It does not hold a story.

The service does not ask for a name, a phone number, or a precise location. It rejects image and file uploads. The optional AI guide is the one place a person can type a sentence. That sentence is redacted and is not written into a table. It stays in process memory for at most four turns and is dropped after 15 minutes of quiet, or when the session is wiped. Using a real external AI provider needs a privacy and data-processing review before any real user's words are handled. This demo uses fictional messages only. With no API key, the guide shows the ordinary menu.

A link check looks at the shape of the address in memory, does not open it, and does not store it. Quick exit and wipe send a delete for this session and then leave or restart. They do not erase browser history, device history, or Telegram history.

Shield results are a triage aid. The wording is "potentially suspicious" or "possible coercion indicators", plus the boxes the person ticked, plus an uncertainty note. The map pins are fictional. Each one is a potential partner and information to verify. Do not travel to a pin.

## Enter TIRZAH

The home page and the header both link to `/enter`. That page is the demo role gate.

- Continue as User opens the fictional user and goes to `/me`.
- Continue as Volunteer opens the volunteer landing page at `/volunteer`, where applicants can apply and existing volunteers can sign in. The fictional demo workspace remains available there as a secondary option.
- Continue as Admin opens the fictional review desk at `/admin`.

Demo mode does not ask for a password. Each button opens one prepared fictional account. Set `TIRZAH_DEMO_AUTH=0` to close those buttons.

A person can apply at `/volunteer/apply`. The application, account, and admin notification are written together to the configured database. Applicants can open their saved status page immediately; the admin overview polls for pending application notifications, and a review creates an in-app approval or rejection notification for the applicant. These notifications are shown after sign-in/status refresh; email and SMS delivery are not configured.

Volunteer applications require a contact method, category, experience summary, languages, availability, and acknowledgement of the conduct requirements. References are optional and are stored only after the applicant confirms permission to share them. Contact details are restricted to the admin application endpoint; reference details are cleared when an application is reviewed. Choosing unavailable removes an approved volunteer from Connect results and prevents new requests, while existing requests remain reviewable. The portal does not support a “more information required” review status.

The role-admin dashboard at `/admin` uses the admin-protected role API. Its application review endpoint supports approval and rejection only; it records the admin handle and decision time. Identity and safeguarding statuses remain separate from application approval. Reviewer notes, reactivation, and requests for additional information are not supported by this API. Reports and supporter verification remain in the separately authenticated Connect Staff Desk at `/connect/admin`; the role-admin token does not grant access there.

## TIRZAH Connect

Connect is a separate desk from the survivor session. The public page lists fictional profiles only. A person can send one moderated request, choose whether to share a phone or an email, and withdraw it while it is still pending. There is no live chat.

Applications collect a display name, a role, and a short summary. They do not accept identity documents. A row stays pending until someone with the review key approves it. Volunteers can receive listening requests only. Set `TIRZAH_CONNECT_ADMIN` in `backend/.env` to open the review desk. The seeded profiles use the password in `backend/data/connect_seed.json`, which is a demo password, not a real credential.

## Layout

- `shared/locales` — every interface string, Amharic and English
- `shared/content` — draft safeguarding, legal, and wellbeing text
- `shared/services.json` — fictional map pins
- `backend/app/engine.py` — the only state machine
- `backend/app/api.py` — website, USSD, and SMS
- `backend/app/models.py` — sessions, slips, and the operational tables
- `backend/app/telegram_bot.py` — Telegram
- `backend/scripts` — fictional facility seed and the retention pass
- `frontend` — website, map, and the two simulators

SQLite is the prototype database (`backend/tirzah.db`). A later PostgreSQL URL can be set with `DATABASE_URL` without changing the tables. Session and referral rows do not grow a profile, a message, or a survivor location. A facility row can carry a fictional desk coordinate.

## Demo path

1. Get Help Now — leave the screen, or choose a path.
2. TIRZAH Shield — tick what you noticed. Read the triage aid, not a conclusion.
3. Service map — fictional pins only.
4. Referral slip — selected categories only.
5. USSD and SMS simulators — same machine, keypad and keywords only.
