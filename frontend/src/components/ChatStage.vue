<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'

import { goalLabel, isUrgent, noticeLabel, phaseAction, remainingLabel, shouldPropose } from '../lib/chat'

type Entry = { role: 'ai' | 'user'; text: string }

const props = defineProps<{
  phase: string
  armed: boolean
  title: string
  goal: string
  msLeft: number
  softMs: number
  showText: boolean
  entries: Entry[]
  translations: Record<string, string>
  challenge: { en: string; zh?: string }[]
  hint: { span: string; sayable: string; reasonZh: string } | null
  error: string
  audioPlaying: boolean
  goalProgress: { done: number; total: number } | null
  turnCount: number
  mode: string
  extended: boolean
  silent: boolean
  manualHint: string
}>()

const emit = defineEmits<{
  (e: 'back'): void
  (e: 'main'): void
  (e: 'replay', text: string): void
  (e: 'replay-mine'): void
  (e: 'toggle-text'): void
  (e: 'translate', text: string): void
  (e: 'end'): void
  (e: 'extend'): void
  (e: 'hint'): void
}>()

const action = computed(() => phaseAction(props.phase, props.armed))
const urgent = computed(() => isUrgent(props.msLeft, props.softMs))
const clock = computed(() => remainingLabel(props.msLeft))
const listening = computed(() => props.phase === 'listening')
const goalProgressLabel = computed(() => goalLabel(props.goalProgress))
const proposal = computed(() =>
  shouldPropose(props.msLeft, props.softMs, props.turnCount, props.mode, props.extended),
)
const notice = computed(() => noticeLabel(props.msLeft))
const extendLabel = computed(() => (props.mode === 'free' ? '再聊 3 分钟' : '再聊 2 分钟'))
const attention = computed(() => props.silent && props.phase === 'listening' && !props.armed)
const speaking = computed(() => props.phase === 'ai_speaking' || props.audioPlaying)
const busy = computed(() => props.phase === 'transcribing' || props.phase === 'thinking')

// A voice note shows its shape rather than its words: fixed heights keep the bar from flickering
// while the same sentence stays on screen.
const BARS = [7, 12, 18, 9, 15, 22, 11, 8, 16, 20, 10, 14, 7, 13, 19, 9, 12, 7]

// With the text on, the thread is a chat log the learner can scroll back through; with it off, the
// screen holds only the sentence being played and the learner's own last answer.
const visible = computed<Entry[]>(() => {
  if (props.showText) return props.entries
  const lastAi = [...props.entries].reverse().find((row) => row.role === 'ai')
  const lastUser = [...props.entries].reverse().find((row) => row.role === 'user')
  return [lastAi, lastUser].filter((row): row is Entry => Boolean(row))
})

const lastAiText = computed(() => {
  const rows = visible.value.filter((row) => row.role === 'ai')
  return rows.length ? rows[rows.length - 1].text : ''
})

const lastUserText = computed(() => {
  const rows = visible.value.filter((row) => row.role === 'user')
  return rows.length ? rows[rows.length - 1].text : ''
})

const thread = ref<HTMLElement | null>(null)

// Early in a single-sentence conversation the screen is mostly empty; the points the scene asks for
// fill it with something the learner can act on, and step aside once the chat has its own history.
const showChallenge = computed(
  () => !props.showText && props.challenge.length > 0 && props.entries.length <= 2,
)

// Turning the text on swaps the two-note view for the whole log: the thread grows without gaining
// entries, so the toggle is part of what has to bring the latest line back into view.
watch(
  () => [props.entries.length, props.showText],
  async () => {
    await nextTick()
    thread.value?.scrollTo({ top: thread.value.scrollHeight })
  },
)

// A blocking hint steps aside after three seconds so it does not cover the next sentence; tapping
// it keeps it open for the rest of the turn.
const hintOpen = ref(false)
const hintPinned = ref(false)
let hintTimer: number | undefined

watch(
  () => props.hint,
  (hint) => {
    window.clearTimeout(hintTimer)
    hintPinned.value = false
    hintOpen.value = Boolean(hint)
    if (hint) hintTimer = window.setTimeout(() => (hintOpen.value = hintPinned.value), 3000)
  },
)

function toggleHint() {
  hintPinned.value = !hintPinned.value
  hintOpen.value = hintPinned.value
}
</script>

<template>
  <section class="stage">
    <header class="top" :class="{ urgent }">
      <div class="row">
        <button class="back" type="button" aria-label="返回" @click="emit('back')">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7" /></svg>
        </button>
        <span class="who">{{ title }}</span>
        <span class="controls">
          <button
            class="icon"
            type="button"
            :aria-pressed="showText"
            aria-label="显示或隐藏文字"
            @click="emit('toggle-text')"
          >
            <span class="aa" aria-hidden="true">Aa</span>
          </button>
          <button class="end" type="button" @click="emit('end')">结束</button>
        </span>
      </div>
      <div class="row sub">
        <span v-if="goal && goal !== title" class="goal">目标：{{ goal }}</span>
        <span v-if="goalProgressLabel" class="points">{{ goalProgressLabel }}</span>
        <span class="clock">{{ clock }}</span>
      </div>
    </header>

    <button v-if="hint && hintOpen" class="hint" type="button" @click="toggleHint">
      <strong>{{ hint.reasonZh }}</strong>
      <span>{{ hint.sayable }}</span>
    </button>
    <p v-if="error" class="error" aria-live="assertive">{{ error }}</p>

    <div ref="thread" class="thread">
      <div v-if="showChallenge" class="challenge">
        <p class="challenge-title">这场要聊到</p>
        <ul>
          <li v-for="(point, index) in challenge" :key="index">
            <span class="en">{{ point.en }}</span>
            <span v-if="point.zh" class="zh">{{ point.zh }}</span>
          </li>
        </ul>
      </div>
      <template v-for="(row, index) in visible" :key="index">
        <div v-if="row.role === 'ai'" class="line-row">
          <span class="avatar" aria-hidden="true">
            <svg viewBox="0 0 24 24">
              <path
                d="M4 6.5A2.5 2.5 0 0 1 6.5 4h11A2.5 2.5 0 0 1 20 6.5v7A2.5 2.5 0 0 1 17.5 16H10l-4 4v-4H6.5A2.5 2.5 0 0 1 4 13.5z"
                fill="currentColor"
              />
              <path
                d="M9 8.8v2.4M12 7.6v4.8M15 8.8v2.4"
                stroke="var(--c-surface)"
                stroke-width="1.6"
                stroke-linecap="round"
              />
            </svg>
          </span>
          <article class="bubble ai" :class="{ note: !showText }">
            <p v-if="showText" class="line">{{ row.text }}</p>
            <p v-if="showText && translations[row.text]" class="zh">{{ translations[row.text] }}</p>

            <div v-if="!showText" class="voice">
              <span class="wave" :class="{ live: speaking }" aria-hidden="true">
                <i v-for="(height, at) in BARS" :key="at" :style="{ height: `${height}px` }"></i>
              </span>
              <button
                class="note-play"
                type="button"
                aria-label="重听这一句"
                @click="emit('replay', row.text)"
              >
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M11 5L6 9H3v6h3l5 4z" />
                  <path d="M15.5 9.2a4 4 0 0 1 0 5.6" />
                  <path d="M18 6.8a7.5 7.5 0 0 1 0 10.4" />
                </svg>
              </button>
            </div>

            <div v-if="showText" class="tools">
              <button
                type="button"
                aria-label="翻译这一句"
                @click="emit('translate', row.text)"
              >
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M3 6.5A3 3 0 0 1 6 3.5h12a3 3 0 0 1 3 3v6a3 3 0 0 1-3 3h-7l-4.5 4.5v-4.5H6a3 3 0 0 1-3-3z" />
                  <path d="M7 8h9" />
                  <path d="M13.8 6.3l2.2 1.7-2.2 1.7" />
                  <path d="M17 12H8" />
                  <path d="M10.1 10.3L7.9 12l2.2 1.7" />
                </svg>
              </button>
              <button type="button" aria-label="重听这一句" @click="emit('replay', row.text)">
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M11 5L6 9H3v6h3l5 4z" />
                  <path d="M15.5 9.2a4 4 0 0 1 0 5.6" />
                  <path d="M18 6.8a7.5 7.5 0 0 1 0 10.4" />
                </svg>
              </button>
            </div>
          </article>
        </div>

        <div v-else class="line-row">
          <article class="bubble me">
            <p class="line">{{ row.text }}</p>
            <div v-if="row.text === lastUserText" class="tools">
              <button type="button" aria-label="回放我的声音" @click="emit('replay-mine')">
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M11 5L6 9H3v6h3l5 4z" />
                  <path d="M15.5 9.2a4 4 0 0 1 0 5.6" />
                </svg>
              </button>
            </div>
          </article>
        </div>
      </template>
    </div>

    <div class="drive">
      <p v-if="notice" class="notice">{{ notice }}</p>
      <div v-if="proposal" class="proposal">
        <span>聊得正好，还是收尾看复盘？</span>
        <button class="more-time" type="button" @click="emit('extend')">{{ extendLabel }}</button>
        <button class="quiet-end" type="button" @click="emit('end')">结束看复盘</button>
      </div>
      <p class="state">{{ action.label }}</p>
      <button
        v-if="phase === 'listening' && !armed"
        class="ask-hint"
        type="button"
        @click="emit('hint')"
      >
        提示我怎么说
      </button>
      <p v-if="manualHint" class="manual-hint"><span>照着说</span>{{ manualHint }}</p>
      <button
        class="main"
        type="button"
        :disabled="action.disabled"
        :data-phase="phase"
        :class="{ live: armed, attention }"
        :aria-label="action.label"
        @click="emit('main')"
      >
        <span v-if="busy" class="sonar" aria-hidden="true"><i></i><i></i><i></i><i></i></span>
        <svg v-else viewBox="0 0 24 24" aria-hidden="true">
          <path d="M12 3a3 3 0 0 1 3 3v6a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3z" />
          <path d="M5 11a7 7 0 0 0 14 0" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
          <path d="M12 18v3" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
        </svg>
      </button>
    </div>
  </section>
</template>

<style scoped>
.stage {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  gap: var(--space-2);
}

/* The right-hand controls keep their place whatever the scene name and goal are, so 结束 never
   moves under the thumb mid-conversation. */
.top {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: 13px;
  color: var(--c-muted);
}

.row {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  min-width: 0;
}

.row.sub {
  font-size: 12px;
}

.who {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--c-text);
  font-size: 15px;
  font-weight: 600;
}

.back {
  display: grid;
  flex-shrink: 0;
  width: var(--tap);
  height: var(--tap);
  margin-left: calc(var(--space-1) * -1);
  place-items: center;
  border: 0;
  background: transparent;
  color: var(--c-text);
}

.back svg {
  width: 22px;
  height: 22px;
  fill: none;
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.goal {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.clock {
  flex-shrink: 0;
  margin-left: auto;
  font-variant-numeric: tabular-nums;
}

.points {
  flex-shrink: 0;
  font-variant-numeric: tabular-nums;
}

.top.urgent .clock {
  color: var(--c-danger);
  font-weight: 700;
}

.controls {
  display: flex;
  flex-shrink: 0;
  gap: var(--space-1);
  margin-left: auto;
}

.icon,
.end {
  display: grid;
  min-width: var(--tap);
  min-height: var(--tap);
  place-items: center;
  border: 1px solid var(--c-border);
  border-radius: 999px;
  background: var(--c-surface);
  color: var(--c-muted);
  font-family: inherit;
}

.icon svg {
  width: 20px;
  height: 20px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
}

.aa {
  font-size: 13px;
  font-weight: 600;
}

.icon[aria-pressed="true"] {
  border-color: var(--c-primary);
  color: var(--c-primary);
}

.end {
  color: var(--c-text);
  font-size: 14px;
}

.hint {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: var(--space-2) var(--space-3);
  border: 0;
  border-radius: var(--radius);
  background: #fff7e6;
  color: #7a4b00;
  font-family: inherit;
  font-size: var(--font-small);
  text-align: left;
}

.hint span {
  color: var(--c-text);
}

.error {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}

.thread {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  min-height: 0;
  padding: var(--space-2) 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  -webkit-overflow-scrolling: touch;
}

/* Pushes the conversation to the bottom while there is room, without the flex-end scrolling bug
   that hides the first messages once the thread overflows. */
.thread > :first-child {
  margin-top: auto;
}

.challenge {
  margin: auto 0;
  padding: var(--space-3) var(--space-4);
  border: 1px dashed var(--c-border);
  border-radius: var(--radius-lg);
  color: var(--c-muted);
}

.challenge-title {
  margin: 0 0 var(--space-2);
  font-size: 13px;
}

.challenge ul {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  margin: 0;
  padding: 0;
  list-style: none;
  font-size: 14px;
  color: var(--c-text);
}

.challenge li {
  display: flex;
  flex-direction: column;
}

.line-row {
  display: flex;
  align-items: flex-end;
  gap: var(--space-2);
}

.line-row:has(.bubble.me) {
  justify-content: flex-end;
}

.avatar {
  display: grid;
  flex-shrink: 0;
  width: 48px;
  height: 48px;
  place-items: center;
  border-radius: 50%;
  background: #dce7fa;
  color: #3f5a86;
}

.avatar svg {
  width: 26px;
  height: 26px;
  fill: currentColor;
}

.bubble {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-lg);
  font-size: 15px;
  line-height: 1.4;
}

.bubble.ai {
  max-width: 82%;
  border: 1px solid var(--c-border);
  background: var(--c-surface);
}

/* A voice note is its own shape: the bar is wider than a text bubble needs to be, which is what
   gives the single-sentence view something to look at while the partner talks. */
.bubble.ai.note {
  min-width: 220px;
  padding: var(--space-3) var(--space-4);
}

.bubble.me {
  max-width: 80%;
  background: #eaf1ff;
}

.line {
  margin: 0;
  font-size: var(--font-body);
}

.zh {
  margin: 0;
  color: var(--c-muted);
  font-size: 14px;
}

.voice {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  min-height: 34px;
}

.wave {
  display: flex;
  flex: 1;
  align-items: center;
  gap: 3px;
}

.wave i {
  flex: 1;
  max-width: 3px;
  border-radius: 2px;
  background: #b9c6dd;
}

.note-play {
  display: grid;
  flex-shrink: 0;
  width: 40px;
  height: 40px;
  place-items: center;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: var(--c-muted);
}

.note-play:active {
  background: rgb(0 0 0 / 6%);
}

.note-play svg {
  width: 22px;
  height: 22px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.wave.live i {
  animation: pulse 900ms ease-in-out infinite;
  background: var(--c-primary);
}

.wave.live i:nth-child(3n) {
  animation-delay: 120ms;
}

.wave.live i:nth-child(3n + 1) {
  animation-delay: 240ms;
}

@keyframes pulse {
  0%,
  100% {
    opacity: 0.55;
  }
  50% {
    opacity: 1;
  }
}

.dur {
  flex-shrink: 0;
  color: var(--c-muted);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}

.tools {
  display: flex;
  gap: var(--space-1);
}

.tools button {
  display: grid;
  width: 40px;
  height: 40px;
  place-items: center;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: var(--c-muted);
}

.bubble.me .tools button {
  color: #33507a;
}

.tools button:active {
  background: rgb(0 0 0 / 6%);
}

.tools svg {
  width: 20px;
  height: 20px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.drive {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--space-2);
  /* The button is the one control a thumb reaches for at the very bottom of the screen, so it sits
     a button-third above the edge instead of touching it. */
  padding: var(--space-2) 0 calc(var(--space-4) + 28px + var(--safe-bottom));
}

.state {
  margin: 0;
  color: var(--c-muted);
  font-size: 13px;
}

.notice {
  margin: 0;
  color: var(--c-danger);
  font-size: 12px;
}

.proposal {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  font-size: 13px;
}

.more-time,
.quiet-end {
  min-height: var(--tap);
  padding: 0 var(--space-3);
  border: 1px solid var(--c-primary);
  border-radius: 999px;
  background: transparent;
  color: var(--c-primary);
  font-family: inherit;
  font-size: 13px;
}

.quiet-end {
  border-color: var(--c-border);
  color: var(--c-muted);
}

.main.attention {
  animation: breathe 1.6s ease-in-out infinite;
}

.ask-hint {
  min-height: var(--tap);
  padding: 0 var(--space-3);
  border: 1px solid var(--c-border);
  border-radius: 999px;
  background: transparent;
  color: var(--c-muted);
  font-family: inherit;
  font-size: 13px;
}

.manual-hint {
  display: flex;
  gap: var(--space-2);
  margin: 0;
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius);
  background: #eef3ff;
  color: var(--c-text);
  font-size: 14px;
}

.manual-hint span {
  flex-shrink: 0;
  color: var(--c-muted);
  font-size: 12px;
}

.main {
  display: grid;
  width: 84px;
  height: 84px;
  place-items: center;
  border: 0;
  border-radius: 50%;
  background: var(--c-primary);
  color: #fff;
  box-shadow: 0 6px 18px rgb(47 111 237 / 32%);
}

.main svg {
  width: 30px;
  height: 30px;
  fill: currentColor;
}

.main.live {
  background: var(--c-danger);
  box-shadow: 0 6px 18px rgb(217 59 59 / 34%);
  animation: breathe 1.8s ease-in-out infinite;
}

/* Recognising keeps the primary colour and shows a voice trace: a grey button reads as "nothing is
   being recorded" exactly when the take has just been sent. */
.main[data-phase="transcribing"],
.main[data-phase="thinking"] {
  background: var(--c-primary);
}

.main[data-phase="opening"],
.main[data-phase="closing"] {
  background: #8a93a3;
  box-shadow: none;
}

.main:disabled {
  background: #b7bec9;
  box-shadow: none;
  animation: none;
}

.sonar {
  display: flex;
  align-items: center;
  gap: 4px;
}

.sonar i {
  width: 4px;
  height: 12px;
  border-radius: 2px;
  background: #fff;
  animation: sonar 900ms ease-in-out infinite;
}

.sonar i:nth-child(2) {
  animation-delay: 120ms;
}

.sonar i:nth-child(3) {
  animation-delay: 240ms;
}

.sonar i:nth-child(4) {
  animation-delay: 360ms;
}

@keyframes sonar {
  0%,
  100% {
    height: 10px;
    opacity: 0.7;
  }
  50% {
    height: 30px;
    opacity: 1;
  }
}

@keyframes breathe {
  0%,
  100% {
    transform: scale(1);
  }
  50% {
    transform: scale(1.06);
  }
}
</style>
