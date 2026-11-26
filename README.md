# Telegram Triage G2 — Inbox Zero in 30 Seconds

**Heads Up: Even Realities Hackathon** · Track 01 Messaging & News + Best Telegram integration
Solo project by Hasanbae0807.

## The problem

Telegram piles up: work groups, crypto channels, personal chats. Opening the
phone to check "is anything important?" costs attention every time. On G2
glasses you only need one answer at a glance: **what matters, and reply in
seconds — hands-free.**

## How it works

1. **Backend (owner's machine, Python + Telethon)** reads the owner's own
   Telegram account (his existing session, read-only): every chat with unread
   messages is scored by a transparent priority model (chat kind, @-mention,
   urgency keywords, unread count with a firehose penalty, recency; bots are
   demoted). For each chat it builds a 1-line summary of the newest unread
   message and two reply drafts (smart default + safe defer). Message text is
   sanitized for the G2 font (no emoji glyphs) and never written to disk.
2. **Glasses app (Vite + TypeScript + Even Hub SDK)** shows ONE chat at a
   time on the 576×288 display: priority label, name, summary, unread count,
   and the reply draft. Nothing else. Design for a glance.
3. **Act in seconds:**
   - **Tap** → send the shown draft (1-tap write).
   - **Scroll down** → skip to the next chat. **Scroll up** → back.
   - **Companion page** → switch draft, or dictate a **voice reply**
     (G2 mic → backend Whisper STT → voice text becomes the draft).
   - **Double-tap** → exit.
   - Queue empty → **Inbox Zero** screen with sent/skipped counters.

## Safety model

- The glasses app holds **no credentials**; the Telegram session never
  leaves the backend, which binds `127.0.0.1` only.
- Sending is **dry-run by default**: the backend logs the exact payload and
  the glasses show `Terkirim (dry-run)`. The owner flips one env flag
  (`TRIAGE_LIVE_SEND=1`) to send for real from his own account. This is
  deliberate: a hackathon demo should never silently message people.
- No funds, no financial advice, only the owner's own chats.

## Run it (3 steps)

Prereqs: Node ≥ 20, Python 3 with Telethon, a Telegram account session
(Telethon `.session` file + `api_id`/`api_hash` in `~/workspace/telegram/`).

```bash
# 1) Backend — serves real inbox data on http://127.0.0.1:8787
cd app/backend
~/workspace/telegram/venv/bin/python server.py
#    optional: GROQ_API_KEY=... enables voice STT; TRIAGE_LIVE_SEND=1 sends for real

# 2) Glasses app
cd app
npm install
npm run dev            # http://localhost:5173

# 3) Simulator (or `npx evenhub qr` for a real G2)
npm run simulate       # Even Hub simulator against the dev server
```

No Telegram session handy? The app falls back to clearly labelled **DEMO**
data so the full UI flow can still be tried end-to-end.

Package for the glasses: `npm run pack` → `out.ehpk`.

## What existed before 23 Nov 2026

Only the official `evenhub-templates/minimal` scaffold pattern (Vite + TS +
SDK wiring) and the owner's pre-existing Telethon patrol session tooling.
Everything else — backend, priority scorer, drafts, triage UI, companion
page, voice pipeline — was built during the hackathon (25–26 Nov).

## Layout

```
app/
  src/main.ts        glasses UI + event routing + voice capture
  index.html         companion page (state, draft switch, voice button)
  backend/server.py  Telegram backend (Telethon, stdlib HTTP, dry-run send)
  app.json           manifest (network whitelist = localhost backend, mic)
```
