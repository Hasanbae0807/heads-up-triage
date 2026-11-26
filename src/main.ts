import {
  waitForEvenAppBridge,
  TextContainerProperty,
  CreateStartUpPageContainer,
  TextContainerUpgrade,
  OsEventTypeList,
} from '@evenrealities/even_hub_sdk'

// Telegram Triage G2 — Inbox Zero dalam 30 detik (Heads Up: Even Realities)
// Track 01 Messaging & News + Best Telegram integration.
//
// Flow (design for a glance — one thing on screen, act in seconds):
//   READ : one priority chat — name, 1-line summary of the newest unread
//          message, unread count, priority label (from the backend scorer).
//   WRITE: TAP sends the shown reply draft (1-tap write). SCROLL skips to
//          the next chat, scroll-up goes back. A voice draft can replace
//          the text draft (G2 mic -> backend STT). DOUBLE-TAP exits.
//   DONE : "Inbox Zero" screen with sent/skipped counters.
//
// Data is REAL: the local backend (backend/server.py) reads the owner's
// own Telegram account (Telethon session, read-only) and classifies /
// drafts. If the backend is unreachable the app falls back to clearly
// labelled DEMO data so the UI can still be tried from the README alone.

const BACKEND = 'http://localhost:8787'

type Chat = {
  id: number
  name: string
  kind: string
  unread: number
  summary: string
  last_time: string
  priority_label: string
  drafts: string[]
}

const DEMO_CHATS: Chat[] = [
  {
    id: -1, name: 'Grup Kerja — Budi', kind: 'group', unread: 12,
    summary: 'Budi: Rapat pindah jam 3 sore, bawa laporan',
    last_time: '14:02', priority_label: 'PENTING',
    drafts: ['Oke, lanjut jam 3 ya', 'Nanti saya balas lengkap dari HP ya'],
  },
  {
    id: -2, name: 'Ade (pribadi)', kind: 'dm', unread: 2,
    summary: 'Udah makan? Pulang jam berapa?',
    last_time: '13:47', priority_label: 'Sedang',
    drafts: ['Pulang jam 6, makan bareng', 'Nanti saya balas lengkap dari HP ya'],
  },
  {
    id: -3, name: 'Channel Crypto — Alpha', kind: 'channel', unread: 48,
    summary: 'BTC tembus resistance, cek chart',
    last_time: '13:15', priority_label: 'Nanti',
    drafts: ['Noted, makasih infonya', 'Nanti saya balas lengkap dari HP ya'],
  },
]

const bridge = await waitForEvenAppBridge()

let chats: Chat[] = []
let index = 0
let draftIdx = 0
let voiceDraft: string | null = null
let sentCount = 0
let skippedCount = 0
let source: 'live' | 'demo' | 'loading' = 'loading'
let statusLine = ''

// --- tiny word-wrap for the 576px glance screen (~42 chars/line) ----------
function wrap(text: string, width = 42, maxLines = 2): string[] {
  const words = text.split(/\s+/)
  const lines: string[] = []
  let cur = ''
  for (const w of words) {
    if ((cur + ' ' + w).trim().length > width) {
      lines.push(cur.trim())
      cur = w
      if (lines.length === maxLines) break
    } else {
      cur += ' ' + w
    }
  }
  if (lines.length < maxLines && cur.trim()) lines.push(cur.trim())
  if (lines.length === maxLines && words.join(' ').length > lines.join(' ').length) {
    lines[maxLines - 1] = lines[maxLines - 1].replace(/…?$/, '…')
  }
  return lines
}

function currentDraft(chat: Chat): string {
  return voiceDraft ?? chat.drafts[draftIdx % chat.drafts.length]
}

function render(): string {
  if (source === 'loading') {
    return 'Telegram Triage G2\nMemuat inbox dari backend…'
  }
  if (chats.length === 0) {
    return (
      'Inbox Zero\n' +
      'Semua chat prioritas beres.\n' +
      `Terkirim: ${sentCount} · Dilewati: ${skippedCount}\n` +
      (source === 'demo' ? '(data DEMO — backend offline)\n' : '') +
      'Dbl-tap: keluar'
    )
  }
  const chat = chats[index]
  const lines = [
    `Triage ${index + 1}/${chats.length} · ${chat.priority_label}${source === 'demo' ? ' · DEMO' : ''}`,
    wrap(chat.name, 42, 1)[0] ?? chat.name,
    ...wrap(`"${chat.summary}"`, 42, 2),
    `Unread: ${chat.unread} · ${chat.last_time}`,
    ...wrap(`Draft: ${currentDraft(chat)}`, 42, 2),
    statusLine || 'Tap: kirim · Geser: lewati',
  ]
  return lines.join('\n')
}

async function upgrade() {
  await bridge.textContainerUpgrade(
    new TextContainerUpgrade({ containerID: 1, containerName: 'main', content: render() }),
  )
}

// --- backend ---------------------------------------------------------------
async function loadInbox() {
  source = 'loading'
  statusLine = ''
  await upgrade()
  try {
    const resp = await fetch(`${BACKEND}/api/inbox`)
    if (!resp.ok) throw new Error(`backend ${resp.status}`)
    const data = await resp.json()
    chats = data.chats as Chat[]
    source = 'live'
  } catch {
    chats = [...DEMO_CHATS]
    source = 'demo'
  }
  index = 0
  draftIdx = 0
  voiceDraft = null
  await upgrade()
}

async function sendCurrent() {
  const chat = chats[index]
  if (!chat) return
  const text = currentDraft(chat)
  statusLine = 'Mengirim…'
  await upgrade()
  let how = 'dry-run'
  try {
    const resp = await fetch(`${BACKEND}/api/reply`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ chat_id: chat.id, text }),
    })
    const data = await resp.json()
    how = data.status ?? 'sent'
  } catch {
    how = 'demo-offline'
  }
  sentCount++
  statusLine = how === 'sent' ? 'Terkirim ✓' : `Terkirim (${how})`
  chats.splice(index, 1)
  if (index >= chats.length) index = Math.max(0, chats.length - 1)
  draftIdx = 0
  voiceDraft = null
  await upgrade()
  setTimeout(() => {
    statusLine = ''
    void upgrade()
  }, 1200)
}

// --- voice reply: G2 mic -> PCM -> backend STT (Whisper) -------------------
let recording = false
let pcmChunks: number[] = []

function pcmToWav(pcm: Uint8Array, sampleRate = 16000): ArrayBuffer {
  const buffer = new ArrayBuffer(44 + pcm.length)
  const view = new DataView(buffer)
  const writeStr = (off: number, s: string) => {
    for (let i = 0; i < s.length; i++) view.setUint8(off + i, s.charCodeAt(i))
  }
  writeStr(0, 'RIFF')
  view.setUint32(4, 36 + pcm.length, true)
  writeStr(8, 'WAVE')
  writeStr(12, 'fmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true) // PCM
  view.setUint16(22, 1, true) // mono
  view.setUint32(24, sampleRate, true)
  view.setUint32(28, sampleRate * 2, true)
  view.setUint16(32, 2, true)
  view.setUint16(34, 16, true)
  writeStr(36, 'data')
  view.setUint32(40, pcm.length, true)
  new Uint8Array(buffer, 44).set(pcm)
  return buffer
}

async function toggleVoice(companionLog: (msg: string) => void) {
  if (!recording) {
    pcmChunks = []
    recording = true
    await bridge.audioControl(true)
    statusLine = 'Merekam suara…'
    await upgrade()
    companionLog('Mic G2 menyala — bicara sekarang, klik lagi untuk berhenti.')
    return
  }
  recording = false
  await bridge.audioControl(false)
  statusLine = 'Memproses suara…'
  await upgrade()
  const pcm = new Uint8Array(pcmChunks)
  try {
    const resp = await fetch(`${BACKEND}/api/stt`, {
      method: 'POST',
      headers: { 'Content-Type': 'audio/wav' },
      body: pcmToWav(pcm),
    })
    const data = await resp.json()
    if (resp.ok && data.text) {
      voiceDraft = String(data.text).slice(0, 140)
      statusLine = 'Draf suara siap — tap untuk kirim'
      companionLog(`STT: "${voiceDraft}"`)
    } else {
      statusLine = 'Suara tidak terbaca'
      companionLog(`STT gagal: ${data.error ?? resp.status} — ${data.note ?? ''}`)
    }
  } catch {
    statusLine = 'STT: backend tidak terjangkau'
    companionLog('STT gagal: backend tidak terjangkau.')
  }
  await upgrade()
}

// Companion-page hooks (buttons in index.html drive the same flow).
;(window as unknown as { __triage: unknown }).__triage = {
  refresh: () => void loadInbox(),
  cycleDraft: () => {
    draftIdx++
    voiceDraft = null
    void upgrade()
  },
  toggleVoice,
  state: () => ({ source, index, total: chats.length, sentCount, skippedCount }),
}

// --- page setup --------------------------------------------------------------
const mainText = new TextContainerProperty({
  xPosition: 0,
  yPosition: 0,
  width: 576,
  height: 288,
  borderWidth: 0,
  borderColor: 5,
  paddingLength: 4,
  containerID: 1,
  containerName: 'main',
  content: render(),
  isEventCapture: 1,
})

const result = await bridge.createStartUpPageContainer(
  new CreateStartUpPageContainer({ containerTotalNum: 1, textObject: [mainText] }),
)
console.log('Page created:', result === 0 ? 'success' : `failed (${result})`)
void loadInbox()

// Event routing (template lessons kept):
//  • CLICK_EVENT is 0 and protobuf omits zero fields — resolve the default
//    INSIDE the envelope check, never with `??` across envelopes.
//  • Taps/lifecycle arrive in sysEvent; scrolls in textEvent.
//  • DOUBLE_CLICK (exit) is a root-level check, before CLICK.
function eventTypeOf(envelope?: { eventType?: OsEventTypeList }): OsEventTypeList | null {
  if (!envelope) return null
  return envelope.eventType ?? OsEventTypeList.CLICK_EVENT
}

const unsubscribe = bridge.onEvenHubEvent(event => {
  if (event.audioEvent) {
    if (recording) {
      const pcm = event.audioEvent.audioPcm as unknown
      if (Array.isArray(pcm)) pcmChunks.push(...(pcm as number[]))
      else if (typeof pcm === 'string') {
        const bin = atob(pcm)
        for (let i = 0; i < bin.length; i++) pcmChunks.push(bin.charCodeAt(i))
      } else if (pcm instanceof Uint8Array) pcmChunks.push(...pcm)
    }
    return
  }

  const sysType = eventTypeOf(event.sysEvent)
  const textType = eventTypeOf(event.textEvent)

  if (sysType === OsEventTypeList.DOUBLE_CLICK_EVENT || textType === OsEventTypeList.DOUBLE_CLICK_EVENT) {
    bridge.shutDownPageContainer(1)
    return
  }

  if (sysType === OsEventTypeList.CLICK_EVENT || textType === OsEventTypeList.CLICK_EVENT) {
    void sendCurrent()
    return
  }

  if (textType === OsEventTypeList.SCROLL_BOTTOM_EVENT) {
    if (chats.length > 0) {
      skippedCount++
      index = (index + 1) % chats.length
      draftIdx = 0
      voiceDraft = null
      statusLine = ''
      void upgrade()
    }
    return
  }

  if (textType === OsEventTypeList.SCROLL_TOP_EVENT) {
    if (chats.length > 0) {
      index = (index - 1 + chats.length) % chats.length
      draftIdx = 0
      voiceDraft = null
      statusLine = ''
      void upgrade()
    }
    return
  }

  if (sysType === OsEventTypeList.SYSTEM_EXIT_EVENT || sysType === OsEventTypeList.ABNORMAL_EXIT_EVENT) {
    unsubscribe()
  }
})
