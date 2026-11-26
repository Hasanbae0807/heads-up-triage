# SUBMIT PACKET — Heads Up: Even Realities Hackathon (DoraHacks)

**Status: SIAP SUBMIT dengan catatan — JANGAN submit sebelum tuan review video + putuskan flag live-send.**
Deadline: **30 Nov 2026 02:59 WIB** · Target submit internal: 29 Nov 21:00 WIB.
Event: https://dorahacks.io/hackathon/even-realities/detail · Registrasi: ✅ (BUIDL #513, solo, "Demo Day: Remote", G2: No)

---

## 1. Isi form DoraHacks (salin-tempel)

**Project name:** Telegram Triage G2

**Tracks:** Track 01 — Messaging & News · juga kandidat **Best Telegram integration**

**Tagline:** Inbox Zero in 30 seconds — Telegram triage on your glasses.

**Description (EN):**

> Telegram piles up: work groups, crypto channels, personal chats. Opening
> your phone just to check "is anything important?" breaks your flow all day.
>
> **Telegram Triage G2** turns the Even G2 into a triage lens. A small local
> backend reads your own Telegram account (Telethon, read-only) and scores
> every chat with unread messages using a transparent priority model —
> chat kind, @-mentions, urgency keywords, unread volume (with a firehose
> penalty for mega-groups), and recency; notification bots are demoted.
> For each chat it prepares a one-line summary of the newest unread message
> and a suggested reply draft.
>
> On the glasses you see exactly ONE chat at a time: priority label, name,
> summary, unread count, draft. **Tap** sends the draft. **Scroll** skips.
> A **voice reply** can be dictated on the G2 mic (backend Whisper STT turns
> it into the draft). Clear the queue and the glasses show **Inbox Zero**
> with your sent/skipped counters. Read → decide → reply, in seconds,
> without touching your phone.
>
> Safety by design: the glasses app holds no credentials; the Telegram
> session stays in the local backend (127.0.0.1 only); message text is
> never written to disk; and sending is dry-run by default — the owner
> explicitly enables live sending from his own account with one env flag.
> No funds, no financial advice, only your own chats.

**How it works (short):** Telethon backend (Python, stdlib HTTP) → priority
scorer + summary/draft generator → REST (`/api/inbox`, `/api/reply`,
`/api/stt`) → Even Hub SDK app (Vite + TS) rendering one glanceable text
container (576×288) + companion page for draft switching and voice capture.

**Repo:** ⏳ repo publik GitHub belum dibuat (token push tidak bisa membuat
repo; dibuat via browser oleh agen induk/tuan, lalu push `app/` + file paket
ini). **Ini satu-satunya blocker keras sebelum submit.**

**Video demo:** `demo-triage.mp4` (45 detik, simulator, data Telegram LIVE) —
di workspace ini; upload ke YouTube/unlisted saat submit. Alur di video:
inbox live termuat → tap kirim draf → scroll lewati → kirim lagi.
Screenshot diam (lebih tajam) juga tersedia di bawah.

**Package:** `app/out.ehpk` (33.525 byte, v0.2.0) — opsional, siap dilampirkan.

## 2. Screenshot final (di folder ini)

| File | Isi |
|---|---|
| `simulator-03-inbox-live.png` (+ `-canvas.png`) | Chat prioritas 1/12 dari data LIVE + halaman companion (source=live) |
| `simulator-04-sent.png` (+ `-canvas.png`) | Setelah tap: antrian 12→11, status "Terkirim (dry-run)" |
| `simulator-05-next.png` (+ `-canvas.png`) | Setelah scroll: chat 2/11, penghitung companion terkirim 1 · dilewati 1 |
| `simulator-06-inbox-zero.png` (+ `-canvas.png`) | **Inbox Zero** — Terkirim: 12 · Dilewati: 1 |
| `simulator-01/02-*.png` | Sesi 1 (25 Nov): UI glance data mock (riwayat) |

## 3. Feature requests ke Even (maks 5, untuk form)

1. **Audio format documentation for `audioEvent`** — sample rate / bit depth
   of the PCM stream is not stated in the docs; we had to assume 16 kHz
   16-bit mono when building the WAV for STT.
2. **A scroll-or-tap "confirm" primitive with haptic-like feedback** — after
   a tap-send there is no way to signal success on the glasses except
   re-rendering text; a tiny built-in ack animation would help write-actions.
3. **Simulator keyboard focus** — under headless X (Xvfb) the simulator
   windows can't take activation without a window manager; a `--focus` /
   always-on-top flag would make CI screenshots much easier.
4. **Text container auto-wrap / ellipsis** — long chat names and summaries
   must be wrapped by hand for the 576×288 canvas; a wrap mode in
   `TextContainerProperty` would remove a whole class of layout bugs.
5. **A documented way to render a small progress/queue indicator** (e.g.
   "3/12") as a system overlay, so apps don't burn text lines on counters.

## 4. Status fitur (jujur, 26 Nov 21:20 WIB)

| Bagian | Status | Bukti |
|---|---|---|
| Backend baca Telegram REAL (sesi tuan, read-only) | ✅ jalan | `/api/inbox` → 12 chat live terklasifikasi; log backend "TG READY" |
| Skor prioritas + label (PENTING/Sedang/Nanti) | ✅ jalan | bot terdemote, grup firehose (>1.000 unread) kena penalti |
| Ringkasan 1 baris + 2 draf balasan per chat | ✅ jalan | terlihat di semua screenshot |
| UI glance 576×288 (1 chat, design-for-a-glance) | ✅ jalan | simulator-03 |
| Tap = kirim draf → antrian berkurang | ✅ jalan (dry-run) | simulator-04: "Terkirim (dry-run)" |
| Scroll lewati / kembali + penghitung | ✅ jalan | simulator-05 |
| Inbox Zero end-state | ✅ jalan | simulator-06: Terkirim 12 · Dilewati 1 |
| Kirim LIVE ke Telegram | ⚠️ kode lengkap, **dimatikan by default** | flag `TRIAGE_LIVE_SEND=1`; keputusan tuan (aturan: sesi Telegram tidak kirim tanpa perintah eksplisit tuan) |
| Voice reply (mic G2 → STT Whisper) | ⚠️ kode lengkap, **belum teruji audio nyata** | endpoint `/api/stt` menjawab 501 rapi tanpa `GROQ_API_KEY`; mic simulator tidak mengalirkan audio uji; jalur PCM→WAV→Groq tertulis + tombol companion ada |
| Fallback data DEMO berlabel (backend mati) | ✅ ada | `src/main.ts` DEMO_CHATS + badge "DEMO" di layar |
| `.ehpk` ter-package | ✅ | `app/out.ehpk` 33.525 byte (min_app_version ter-stamp 2.2.10 oleh CLI) |
| Video demo ≤3 mnt | ✅ | `demo-triage.mp4` 45 dtk (data live) |
| Repo publik + submit DoraHacks | ❌ belum | langkah terpisah setelah review tuan |

**Skor jujur kesiapan submit: 41/50** (konsep 40/50 di riset; eksekusi
end-to-end data real + video + paket menutup sebagian besar gap "technical
execution". Yang menahan: kirim masih dry-run secara default dan voice belum
teruji audio nyata — dua-duanya keputusan/keterbatasan yang didokumentasikan
terbuka, bukan cacat tersembunyi.)

## 5. Sisa langkah (berurutan)

1. **Agen induk/tuan:** buat repo GitHub publik (mis. `telegram-triage-g2`),
   push isi `app/` + README + screenshot + SUBMIT-PACKET ini.
2. **Tuan review** `demo-triage.mp4` (±1 menit) — persetujuan video sebelum submit.
3. **Keputusan tuan:** submit dengan dry-run (aman, apa adanya) ATAU izinkan
   satu kirim live ke Saved Messages sebagai bukti kirim nyata + naikkan
   `TRIAGE_LIVE_SEND` untuk rekaman ulang singkat. (Default rekomendasi:
   submit apa adanya — jujur dan sesuai aturan sesi Telegram.)
4. **Submit** di DoraHacks sebelum 30 Nov 02:59 WIB (target 29 Nov 21:00):
   tempel deskripsi §1, lampirkan repo, video, screenshot 03–06, feature
   requests §3, .ehpk opsional.
5. (Opsional, nilai tambah) set `GROQ_API_KEY` di backend + uji voice sekali
   di simulator/companion sebelum submit; perbarui §4 bila lolos.

**Catatan privasi:** screenshot + video menampilkan nama/isi chat Telegram
asli tuan (itu inti demo "data real"). Yang menilai = juri hackathon lewat
halaman submission. Bila tuan keberatan, alternatifnya: rekam ulang dengan
akun/grup uji — butuh ±30 menit dan data jadi tidak "real" lagi.
