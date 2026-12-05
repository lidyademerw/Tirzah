# TIRZAH Connect

Safe, consent-based matching and encrypted one-to-one support module for **TIRZAH** (BRUH-Enat Women's Tech Innovation Hackathon 2026, Addis Ababa).

> **Demo data: fictional** — All 8 pre-seeded volunteers and 2 conversations are fictional demonstration entries (`fictional=True`).

---

## Setup Steps

### 1. Backend (FastAPI + SQLAlchemy — PostgreSQL or SQLite)
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

Optional environment variables:
- `DATABASE_URL`: PostgreSQL URL (e.g. `postgresql+psycopg://user:pass@localhost:5432/tirzah`) or local SQLite (`sqlite:///.../tirzah.db`).
- `TIRZAH_CONNECT_KEY`: 32-byte URL-safe base64 Fernet encryption key (messages & contact values at rest).
- `TIRZAH_CONNECT_ADMIN`: Admin token required for `/api/admin/volunteers` and `/api/admin/conversations/{id}/freeze`.
- `TIRZAH_CONNECT_RETENTION_DAYS`: Auto-delete window after a conversation ends (default: `7`).
- `TIRZAH_SAFEGUARDING_HOOK_URL`: Configurable review hook for minor/under-18 safeguarding routing.

Apply SQL schema (if running an existing database manually; startup also auto-creates/migrates tables):
```bash
# Inspect migration SQL:
# backend/migrations/001_tirzah_connect.sql
```

Start backend:
```bash
uvicorn app.main:app --port 8000
```

### 2. Frontend (React + Vite)
```bash
cd frontend
npm install
npm run dev
```
Open `http://127.0.0.1:5173/connect`.

### 3. Telegram Bot (`/connect`)
```bash
cd backend
TELEGRAM_BOT_TOKEN=<your-bot-token> python -m app.telegram_bot
```
Users can run `/connect` in Telegram to browse approved volunteers via inline buttons, confirm consent, and receive either a clean web chat link (`/connect/chat/{id}` with zero contact info in the URL) or a consented Telegram handle.

---

## 5-Step Judge Demo Script

1. **Seeker Matching & Consent Reveal (<= 4 taps, `/connect`)**
   - Select **What do you need support with?** (`Legal information`), language (`Amharic` or `English`), channel (`Phone call` or `Telegram`), and tap **Match me**.
   - Show that **Tigest S. (suspended)** and **Meron A. (expired >90 days)** never appear, and no contact details appear on cards.
   - Tap **Request contact** on **Dawit M. (Demo data: fictional)**, confirm the Consent screen, and show the revealed phone/SMS contact with **Call**, **Copy**, and `"Use a safe device and number. Quick exit is available."`
2. **Minor Safeguarding Routing (`/connect`)**
   - Tick **"This request involves someone under 18"**. Show that matches restrict immediately to safeguarding-trained volunteers (`Rahel T.`, `Selamawit G.`), a safeguarding notice appears, and instant-share is suppressed.
3. **Real-Time Two-Tab Encrypted Chat (`/connect/chat/...`)**
   - Tap **Message in TIRZAH** on **Rahel T.** in Tab 1 (Seeker).
   - Open `/connect/volunteer` in Tab 2, click **Rahel T. (Counsellor, Safeguarding)**, and click **Open chat as volunteer** (`?role=volunteer`).
   - Send messages back and forth in real time (typing indicator + read receipts). Try sending a crisis keyword (e.g. `"hurt myself"`) to trigger the cautious `991` notice and volunteer prompt; test blocking images (`data:image/...` rejected with `415`).
   - Click **Delete conversation now** to immediately remove the conversation and its encrypted messages.
4. **Volunteer Onboarding & Instant Share Toggle (`/connect/volunteer`)**
   - Register a new volunteer with phone/Telegram channels and code of conduct + confidentiality agreements. Show `status: pending` hides them from seekers until approved.
5. **Admin Verification & Chat Freeze (`/connect/admin`)**
   - Unlock with `TIRZAH_CONNECT_ADMIN`, **Approve** the new volunteer (assigns 90-day verification expiry), inspect safety reports, and test **Freeze chat** on a flagged conversation.

---

## Key Limitations & Open Questions for Safety Review

1. **Volunteer Vetting Process**: Current MVP verifies volunteers via an admin token and self-declared organization references. A production deployment requires clear vetting SOPs (background checks, Ethiopia-recognized NGO/counselling credentials, reference verification).
2. **Data Hosting & Jurisdiction**: Encrypted contact records and chat logs stay in `DATABASE_URL` with Fernet keys in env secrets; production needs KMS key rotation, TLS termination, and Ethiopian/regional hosting compliance review.
3. **Legal Review & Mandatory Reporting**: Under-18 safeguarding routing exposes `TIRZAH_SAFEGUARDING_HOOK_URL` without inventing mandatory-reporting obligations; qualified Ethiopian legal counsel must define exact escalation workflows before real minor use.
4. **Safeguarding Policy & Moderation**: Admins can freeze flagged conversations and suspend volunteers; ongoing moderator staffing, escalation SLAs, and trauma-informed review training are operational prerequisites.
5. **External Channel Notification Limits**: TIRZAH cannot control end-to-end encryption, screenshots, notification previews, or message deletion once a survivor steps out to Telegram, phone calls, or SMS—these limits are surfaced explicitly on every screen alongside Quick Exit.

---

## Authentication, Sessions & Threat Model

### Seeker Anonymous Session & Multi-Device Resume
- Seekers require **zero personal data** (no email, phone, or real name). Starting a session (`POST /api/auth/seeker/session`) issues a **256-bit cryptographically random token**, stores only its SHA-256 hash in `seeker_sessions`, and sets an **`HttpOnly`, `SameSite=Strict`, `Secure` (HTTPS)** cookie (`tirzah_seeker`) with an ephemeral `sessionStorage` fallback cleared on Quick Exit / Erase.
- **Resume Code**: Tapping **"Save my chat to another device"** (`POST /api/auth/seeker/resume-code`) generates a 4-word passphrase hashed with **Argon2id** (`ResumeCredential`). After **5 failed resume attempts**, verification locks for **15 minutes** (`429`).

### Volunteer & Admin Two-Factor Authentication
- Demo Volunteer (`Demo data: fictional`): `rahel@demo.tirzah.local` / `TirzahDemo#2026` (plus Demo OTP `123456` when `TIRZAH_DEMO_AUTH` is enabled, or real TOTP from encrypted `mfa_secret_encrypted`).
- Demo Admin (`Demo data: fictional`): `admin@demo.tirzah.local` / `TirzahAdmin#2026` (plus Demo OTP `123456` when enabled, or real TOTP).
- Access tokens expire after **15 minutes**; refresh tokens rotate on every `/api/auth/refresh` call and revoke individually (`/api/auth/logout`) or across all devices (`/api/auth/logout-all`).

### Threat Model Table

| Risk | Mitigation Implemented |
| :--- | :--- |
| Guessed conversation URL / IDOR across seekers | Conversation ownership enforced on every HTTP route and WebSocket handshake (`owner_key` / `SeekerSession` / assigned `volunteer_id`); random UUIDs only. |
| Shared device session forensic trace | No persistent `localStorage` auth tokens; `HttpOnly; SameSite=Strict` cookie + Quick Exit wipes `sessionStorage`, deletes server session & navigates immediately (`window.location.replace`). |
| Unapproved, suspended, or expired responder access | `require_volunteer` checks active `approved` status and 90-day `verification_expires_at` on login, refresh, dashboard, and WebSocket connect. |
| Brute force on passwords or resume codes | Argon2id slow hashing, constant-time token comparison, generic error messages (no account enumeration), per-IP rate limits, and 5-failure 15-minute resume lockout. |
| Automated bot flooding / spam chats | SHA-256 proof-of-work challenge (`GET /api/auth/challenge`) verified on chat creation + per-IP & per-session rate limiting (never gating `/help` emergency pages). |
| Abuse of admin privilege on survivor chats | `admin_read_reported_messages` blocks reading any non-reported chat (`403`) and writes a mandatory `AuditLog` entry without logging message contents. |
| Intimate image collection or XSS/CSRF | Text-only enforcement (`415` on image/video data URLs, zero file inputs), SameSite=Strict cookies + CSRF header/origin checks, strict CSP & security headers (`HSTS`, `nosniff`, `no-referrer`). |

