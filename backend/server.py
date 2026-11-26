#!/usr/bin/env python3
"""Telegram Triage G2 — backend.

Serves the Even G2 glasses app (frontend in ../src) with REAL Telegram data
from the owner's own account, via his existing Telethon session.

Design rules (hackathon + owner safety):
  - Binds 127.0.0.1 only. No API keys in the app; the session stays here.
  - Reads are read-only: dialogs + last messages of chats with unread > 0.
  - Sending a reply is DRY-RUN by default: the exact payload is logged and
    returned, nothing is transmitted. Set TRIAGE_LIVE_SEND=1 to actually
    send via the owner's account (owner's explicit choice, his account).
  - Message bodies are never written to disk by this server.
  - Session file is COPIED to /tmp so the patrol sweep's sqlite lock is
    never contended.

Endpoints:
  GET  /api/health  -> {ok, live_send, session}
  GET  /api/inbox   -> {generated_at, source, chats: [...]}  (priority-sorted)
  POST /api/reply   -> {chat_id, text} -> {status: sent|dry-run, ...}
  POST /api/stt     -> WAV body -> {text} (needs GROQ_API_KEY; else 501)

Run:  ~/workspace/telegram/venv/bin/python server.py
"""
import asyncio
import json
import os
import re
import shutil
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from telethon import TelegramClient
from telethon.tl.types import MessageEntityMentionName

BASE = os.path.expanduser("~/workspace/telegram")
WORKDIR = "/tmp/triage-g2"
PORT = 8787
LIVE_SEND = os.environ.get("TRIAGE_LIVE_SEND") == "1"
REFRESH_TTL = 45  # seconds

# ---------------------------------------------------------------------------
# Priority classification (deterministic, documented in README).
# Score = kind base + mention + keyword signals + unread + recency.
# ---------------------------------------------------------------------------
KEYWORD_RULES = [
    (r"\b(urgent|penting|darurat|asap|segera|hari ini|deadline)\b", 15),
    (r"\b(tolong|bantu|bantuan)\b", 10),
    (r"\b(rapat|meeting|jadwal|pindah|geser|zoom|gmeet)\b", 10),
    (r"\b(bayar|transfer|invoice|tagihan|lunas)\b", 10),
    (r"\b(gagal|error|bug|down|bermasalah)\b", 10),
]
KIND_BASE = {"dm": 40, "group": 25, "channel": 10, "bot": 5}


def classify(kind, text, unread, mentioned, age_seconds):
    score = KIND_BASE.get(kind, 10)
    if mentioned:
        score += 30
    kw = 0
    low = (text or "").lower()
    for pattern, weight in KEYWORD_RULES:
        if re.search(pattern, low):
            kw += weight
    score += min(kw, 25)
    score += min(unread, 20)
    if unread > 1000:
        score -= 15  # firehose chat: nobody replies there; deprioritize
    if age_seconds < 3600:
        score += 10
    elif age_seconds < 6 * 3600:
        score += 5
    label = "PENTING" if score >= 70 else ("Sedang" if score >= 45 else "Nanti")
    return score, label


TIME_RE = re.compile(r"jam\s+(\d{1,2})(?:[.:](\d{2}))?", re.I)
TIME_RE2 = re.compile(r"\b(\d{1,2})[.:](\d{2})\b")


def make_drafts(kind, text):
    """Two glanceable reply drafts. First = smart default, second = safe defer."""
    low = (text or "").lower()
    m = TIME_RE.search(text or "") or TIME_RE2.search(text or "")
    if m:
        hh = m.group(1)
        mm = m.group(2) or "00"
        first = f"Oke, lanjut jam {hh}.{mm} ya"
    elif re.search(r"\b(rapat|meeting|jadwal|pindah|geser)\b", low):
        first = "Oke, noted - ikut jadwal terbaru"
    elif "?" in (text or ""):
        first = "Siap, saya cek dulu ya"
    elif re.search(r"\b(makan|pulang|berangkat|jalan)\b", low):
        first = "Siap, nanti kabar-kabarin lagi ya"
    elif kind == "channel":
        first = "Noted, makasih infonya"
    elif re.search(r"\b(tolong|bantu)\b", low):
        first = "Siap, saya bantu cek sekarang"
    else:
        first = "Siap, noted"
    return [first, "Nanti saya balas lengkap dari HP ya"]


EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U00002B00-\U00002BFF"
    "\U0001F1E6-\U0001F1FF\uFE0F\u200D\u20E3]"
)


def glasses_safe(s):
    """The G2 LVGL font has no emoji glyphs — strip them for display."""
    return EMOJI_RE.sub("", s or "").strip()


def summarize(kind, sender, text):
    body = glasses_safe(re.sub(r"\s+", " ", (text or "")).strip())
    if not body:
        body = "(pesan tanpa teks / media)"
    if kind in ("group", "channel") and sender:
        body = f"{glasses_safe(sender)}: {body}"
    return body[:110]


# ---------------------------------------------------------------------------
# Telegram state (owned by the asyncio thread)
# ---------------------------------------------------------------------------
class TgState:
    def __init__(self):
        self.client = None
        self.me_id = None
        self.me_username = None
        self.cache = {"generated_at": 0, "chats": []}
        self.entities = {}
        self.lock = threading.Lock()
        self.loop = None

    async def build_inbox(self):
        chats = []
        now = time.time()
        async for d in self.client.iter_dialogs():
            if d.archived:
                continue
            unread = d.unread_count or 0
            if unread <= 0:
                continue
            msg = d.message
            if msg is None:
                continue
            is_bot = bool(getattr(d.entity, "bot", False)) if d.is_user else False
            kind = ("bot" if is_bot else "dm") if d.is_user else ("group" if d.is_group else "channel")
            text = msg.message or ""
            sender = ""
            if kind != "dm":
                try:
                    s = await msg.get_sender()
                    sender = getattr(s, "first_name", None) or getattr(s, "title", "") or ""
                except Exception:
                    sender = ""
            mentioned = False
            if self.me_username and f"@{self.me_username}".lower() in text.lower():
                mentioned = True
            for ent in (msg.entities or []):
                if isinstance(ent, MessageEntityMentionName) and ent.user_id == self.me_id:
                    mentioned = True
            age = now - msg.date.timestamp()
            score, label = classify(kind, text, unread, mentioned, age)
            cid = d.id
            self.entities[cid] = d.entity
            display = glasses_safe(d.name or " ".join(
                x for x in [getattr(d.entity, "first_name", ""),
                            getattr(d.entity, "last_name", "")] if x
            ) or getattr(d.entity, "title", "")) or "(tanpa nama)"
            chats.append({
                "id": cid,
                "name": display,
                "kind": kind,
                "unread": unread,
                "summary": summarize(kind, sender, text),
                "last_time": msg.date.strftime("%H:%M"),
                "priority_score": score,
                "priority_label": label,
                "mentioned": mentioned,
                "drafts": make_drafts(kind, text),
            })
        chats.sort(key=lambda c: (-c["priority_score"], -c["unread"]))
        with self.lock:
            self.cache = {"generated_at": now, "chats": chats[:12]}
        return self.cache

    async def refresh_if_stale(self):
        with self.lock:
            age = time.time() - self.cache["generated_at"]
        if age > REFRESH_TTL:
            await self.build_inbox()

    async def send_reply(self, chat_id, text):
        entity = self.entities.get(chat_id)
        if entity is None:
            entity = await self.client.get_entity(chat_id)
        await self.client.send_message(entity, text)


TG = TgState()


def env_proxy():
    raw = (os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
           or os.environ.get("HTTP_PROXY") or os.environ.get("http_proxy"))
    if not raw:
        return None
    u = urlparse(raw)
    return {"proxy_type": "http", "addr": u.hostname, "port": u.port,
            "username": u.username, "password": u.password, "rdns": True}


async def tg_main():
    os.makedirs(WORKDIR, exist_ok=True)
    src = f"{BASE}/seyyi.session"
    dst = f"{WORKDIR}/seyyi.session"
    shutil.copyfile(src, dst)
    cred = json.load(open(f"{BASE}/credentials.json"))
    client = TelegramClient(dst.replace(".session", ""), cred["api_id"],
                            cred["api_hash"], proxy=env_proxy())
    await client.connect()
    if not await client.is_user_authorized():
        print("SESSION_NOT_AUTHORIZED — backend cannot read Telegram", flush=True)
        return
    TG.client = client
    me = await client.get_me()
    TG.me_id = me.id
    TG.me_username = me.username
    TG.loop = asyncio.get_running_loop()
    await TG.build_inbox()
    print(f"TG READY — inbox cached ({len(TG.cache['chats'])} priority chats)", flush=True)
    while True:
        await asyncio.sleep(REFRESH_TTL)
        try:
            await TG.build_inbox()
        except Exception as e:  # keep serving the last good snapshot
            print(f"refresh failed: {e}", flush=True)


def tg_thread():
    asyncio.run(tg_main())


# ---------------------------------------------------------------------------
# HTTP layer
# ---------------------------------------------------------------------------
def run_coro(coro, timeout=30):
    fut = asyncio.run_coroutine_threadsafe(coro, TG.loop)
    return fut.result(timeout=timeout)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # quiet: no message bodies in logs
        pass

    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self._json(200, {})

    def do_GET(self):
        if self.path.startswith("/api/health"):
            self._json(200, {"ok": TG.client is not None,
                             "live_send": LIVE_SEND,
                             "session": "authorized" if TG.client else "pending"})
        elif self.path.startswith("/api/inbox"):
            if TG.client is None:
                self._json(503, {"error": "telegram-not-ready"})
                return
            try:
                run_coro(TG.refresh_if_stale(), timeout=40)
            except Exception as e:
                self._json(500, {"error": f"refresh-failed: {e}"})
                return
            with TG.lock:
                snap = dict(TG.cache)
            self._json(200, {"generated_at": snap["generated_at"],
                             "source": "telegram-live",
                             "live_send": LIVE_SEND,
                             "chats": snap["chats"]})
        else:
            self._json(404, {"error": "not-found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        if self.path.startswith("/api/reply"):
            try:
                payload = json.loads(raw or b"{}")
                chat_id = int(payload["chat_id"])
                text = str(payload["text"])[:500]
            except Exception:
                self._json(400, {"error": "bad-payload"})
                return
            if not LIVE_SEND:
                print(f"DRY-RUN reply -> chat {chat_id}: {text!r}", flush=True)
                self._json(200, {"status": "dry-run", "chat_id": chat_id,
                                 "text": text,
                                 "note": "TRIAGE_LIVE_SEND!=1 — nothing transmitted"})
                return
            try:
                run_coro(TG.send_reply(chat_id, text), timeout=30)
                self._json(200, {"status": "sent", "chat_id": chat_id, "text": text})
            except Exception as e:
                self._json(500, {"error": f"send-failed: {e}"})
        elif self.path.startswith("/api/stt"):
            key = os.environ.get("GROQ_API_KEY")
            if not key:
                self._json(501, {"error": "stt-not-configured",
                                 "note": "Set GROQ_API_KEY on the backend to enable Whisper STT"})
                return
            try:
                import urllib.request
                boundary = "----triageg2stt"
                parts = (
                    f"--{boundary}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\n"
                    f"whisper-large-v3\r\n"
                    f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; "
                    f"filename=\"voice.wav\"\r\nContent-Type: audio/wav\r\n\r\n"
                ).encode() + raw + f"\r\n--{boundary}--\r\n".encode()
                req = urllib.request.Request(
                    "https://api.groq.com/openai/v1/audio/transcriptions",
                    data=parts, method="POST",
                    headers={"Authorization": f"Bearer {key}",
                             "Content-Type": f"multipart/form-data; boundary={boundary}"})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    data = json.loads(resp.read())
                self._json(200, {"text": data.get("text", "")})
            except Exception as e:
                self._json(500, {"error": f"stt-failed: {e}"})
        else:
            self._json(404, {"error": "not-found"})


if __name__ == "__main__":
    threading.Thread(target=tg_thread, daemon=True).start()
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Triage backend on http://127.0.0.1:{PORT} (live_send={LIVE_SEND})", flush=True)
    server.serve_forever()
