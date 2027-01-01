<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import ChatStage from '../components/ChatStage.vue'
import { api } from '../lib/api'
import { closeStream, createAudioQueue, openStream, playClip, recordSentence } from '../lib/chatAudio'
import { newUtteranceId, postUtterance, sseEvents } from '../lib/chatStream'

type Opened = {
  sessionId: string
  mode: string
  scenarioTitleZh: string
  goalZh: string
  openingText: string
  openingAudioUrl: string
  audioUnavailable: boolean
  vadStopMs: number
  softLimitSec: number
  hardLimitSec: number
  endsAt: string
  challengePoints: { en: string; zh?: string }[]
}

const route = useRoute()
const router = useRouter()

const session = ref<Opened | null>(null)
const phase = ref('opening')
const armed = ref(false)
const hint = ref<{ span: string; sayable: string; reasonZh: string } | null>(null)
const error = ref('')
const showText = ref(false)
const msLeft = ref(0)
const history = ref<{ role: 'ai' | 'user'; text: string }[]>([])
const translations = ref<Record<string, string>>({})
const audioByText = ref<Record<string, string[]>>({})

const aiPlaying = ref(false)
const queue = createAudioQueue((playing) => (aiPlaying.value = playing))
const softMs = computed(() => (session.value?.softLimitSec ?? 180) * 1000)
const lastAudioUrl = ref('')
let mineUrl = ''

let stream: MediaStream | undefined
let sentence: ReturnType<typeof recordSentence> | undefined
// A forgotten tap would otherwise record until the page is closed.
const TAKE_LIMIT_MS = 30_000
let takeTimer: number | undefined
let deadline = 0
let tick: number | undefined
let wakeLock: { release(): Promise<void> } | undefined
let stopped = false

async function begin() {
  const mode = route.query.mode === 'free' ? 'free' : 'roleplay'
  const slug = typeof route.query.scenario === 'string' ? route.query.scenario : undefined
  try {
    session.value = await api.post<Opened>('/api/chat/sessions', { mode, scenarioSlug: slug })
  } catch (err) {
    error.value = (err as Error).message
    return
  }
  deadline = new Date(session.value.endsAt).getTime()
  lastAudioUrl.value = session.value.openingAudioUrl
  audioByText.value = { [session.value.openingText]: [session.value.openingAudioUrl] }
  history.value.push({ role: 'ai', text: session.value.openingText })
  msLeft.value = deadline - Date.now()
  tick = window.setInterval(() => {
    msLeft.value = deadline - Date.now()
    if (msLeft.value <= 0) void finish()
  }, 1000)
  phase.value = 'ai_speaking'
  if (!session.value.audioUnavailable) queue.play(session.value.openingAudioUrl)
  await queue.wait()
  if (!stopped) await startListening()
}

async function keepAwake() {
  try {
    return await navigator.wakeLock?.request('screen')
  } catch {
    return undefined
  }
}

async function startListening() {
  if (stopped || msLeft.value <= 0) return
  phase.value = 'listening'
  armed.value = false
  hint.value = null
}

// Press to talk, press again to send. Listening to the room on the off chance the learner speaks
// turned every cough into a turn and a 没听清 banner, so the take waits for a tap.
async function toggleTake() {
  if (!session.value) return
  if (sentence) {
    await submit()
    return
  }
  error.value = ''
  try {
    if (!stream) stream = await openStream()
  } catch (err) {
    error.value = (err as Error).message
    return
  }
  try {
    sentence = recordSentence(stream)
    await sentence.start()
    armed.value = true
    takeTimer = window.setTimeout(() => void submit(), TAKE_LIMIT_MS)
  } catch (err) {
    sentence = undefined
    error.value = (err as Error).message
  }
}

async function submit() {
  if (!session.value || !sentence) return
  window.clearTimeout(takeTimer)
  phase.value = 'transcribing'
  armed.value = false
  const take = await sentence.stop()
  sentence = undefined
  if (mineUrl) URL.revokeObjectURL(mineUrl)
  mineUrl = URL.createObjectURL(take.blob)
  try {
    const body = await postUtterance(
      session.value.sessionId,
      take.blob,
      newUtteranceId(),
      take.durationMs,
    )
    // One turn is one message: the partner's sentences are joined into a single bubble while they
    // still play as separate clips.
    const clips: string[] = []
    let said = ''
    for await (const event of sseEvents(body.getReader())) {
      if (event.event === 'asr') {
        phase.value = 'thinking'
        if (event.data.retry) {
          // Nothing was heard, so nothing belongs in the transcript: an empty bubble would sit
          // there for the rest of the conversation.
          error.value = '没听清，再说一次'
          await startListening()
          return
        }
        history.value.push({ role: 'user', text: event.data.text })
      } else if (event.event === 'hint') {
        hint.value = event.data
      } else if (event.event === 'reply') {
        said = said ? `${said} ${event.data.text}` : event.data.text
        if (event.data.audioUrl) clips.push(event.data.audioUrl)
        phase.value = 'ai_speaking'
        if (!event.data.audioUnavailable) queue.play(event.data.audioUrl)
      } else if (event.event === 'turn_end' && said) {
        history.value.push({ role: 'ai', text: said })
        audioByText.value = { ...audioByText.value, [said]: clips }
      }
    }
  } catch (err) {
    error.value = (err as Error).message
    await startListening()
    return
  }
  await queue.wait()
  if (!stopped) await startListening()
}

async function main() {
  error.value = ''
  if (phase.value === 'ai_speaking') {
    // Interrupting is the same button: the reply stays stored and the learner talks over it.
    queue.stop()
    void api
      .post(`/api/chat/sessions/${session.value?.sessionId}/interrupt`, {})
      .catch(() => undefined)
    await startListening()
    return
  }
  if (phase.value === 'listening') await toggleTake()
}

function replay(text: string) {
  // A message can be several clips; the queue plays them in order so they never overlap.
  const clips = audioByText.value[text] ?? (lastAudioUrl.value ? [lastAudioUrl.value] : [])
  queue.stop()
  clips.forEach((url) => queue.play(url))
}

function replayMine() {
  if (!mineUrl) return
  void playClip(mineUrl)
}

async function translateAi(text: string) {
  if (!text || translations.value[text]) return
  try {
    const got = await api.post<{ zh: string }>('/api/chat/translate', { text })
    translations.value = { ...translations.value, [text]: got.zh }
  } catch (err) {
    error.value = (err as Error).message
  }
}

async function finish() {
  if (!session.value || phase.value === 'closing') return
  phase.value = 'closing'
  window.clearInterval(tick)
  queue.stop()
  sentence?.stop().catch(() => undefined)
  sentence = undefined
  try {
    await api.post(`/api/chat/sessions/${session.value.sessionId}/close`, {})
  } catch (err) {
    error.value = (err as Error).message
    return
  }
  // The report is its own page: the conversation ends here and the summary is read there.
  await router.push(`/chat/${session.value.sessionId}/report`)
}

onMounted(async () => {
  wakeLock = await keepAwake()
  await begin()
})

onBeforeUnmount(() => {
  stopped = true
  window.clearInterval(tick)
  window.clearTimeout(takeTimer)
  queue.stop()
  if (mineUrl) URL.revokeObjectURL(mineUrl)
  closeStream(stream)
  void wakeLock?.release().catch(() => undefined)
  if (session.value && phase.value !== 'closing') {
    // Leaving the page still banks the conversation: the analysis runs behind the request.
    navigator.sendBeacon?.(`/api/chat/sessions/${session.value.sessionId}/close`)
  }
})
</script>

<template>
  <section class="chat">
    <ChatStage
      :phase="phase"
      :armed="armed"
      :title="session?.scenarioTitleZh ?? '对话'"
      :goal="session?.goalZh ?? ''"
      :ms-left="msLeft"
      :soft-ms="softMs"
      :show-text="showText"
      :entries="history"
      :translations="translations"
      :challenge="session?.challengePoints ?? []"
      :hint="hint"
      :error="error"
      :audio-playing="aiPlaying"
      @main="main"
      @back="router.back()"
      @replay="replay"
      @replay-mine="replayMine"
      @toggle-text="showText = !showText"
      @translate="translateAi"
      @end="finish"
    />
  </section>
</template>

<style scoped>
.chat {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  gap: var(--space-3);
}

.log {
  max-height: 38vh;
  display: flex;
  flex-direction: column;
  padding: var(--space-3);
  border: 1px solid var(--c-border);
  border-radius: var(--radius-lg);
  background: var(--c-surface);
}

.log-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: var(--font-small);
}

.log-top button {
  min-height: var(--tap);
  border: 0;
  background: none;
  color: var(--c-primary);
  font-family: inherit;
  font-size: 14px;
}

.log ul {
  margin: 0;
  padding: 0;
  overflow-y: auto;
  list-style: none;
}

.log li {
  margin: var(--space-1) 0;
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius);
  font-size: 14px;
}

.log li.ai {
  background: var(--c-bg);
  color: var(--c-muted);
}

.log li.user {
  background: #eaf1ff;
}
</style>
