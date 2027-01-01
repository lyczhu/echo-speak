<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import AudioButton from '../components/AudioButton.vue'
import SubPage from '../components/SubPage.vue'
import { api } from '../lib/api'
import { cardForTurn, firstOpenIndex } from '../lib/chatReview'
import type { GoalPoint, ReviewItem, ReviewPayload, ReviewStats, TimelineDot } from '../lib/chatReview'
import { closeStream, openStream, recordSentence } from '../lib/chatAudio'

const route = useRoute()
const sessionId = String(route.params.sessionId)

const status = ref('pending')
const items = ref<ReviewItem[]>([])
const timeline = ref<TimelineDot[]>([])
const said = ref<string[]>([])
const chunks = ref<string[]>([])
const points = ref<GoalPoint[]>([])
const goalDone = ref(0)
const goalTotal = ref(0)
const stats = ref<ReviewStats | null>(null)
const error = ref('')
// One card stays open at a time: the page reads like a list of findings, not a wall of text.
const open = ref(firstOpenIndex())
// The index of the sentence being read back, so a second tap on another row cannot start a
// recording while the first one is still open.
const following = ref<number | null>(null)

let stream: MediaStream | undefined
let recorder: ReturnType<typeof recordSentence> | undefined
let followTimer: number | undefined
let stopped = false

async function load() {
  try {
    const got = await api.get<ReviewPayload>(`/api/chat/sessions/${sessionId}/review`)
    apply(got)
    // The analysis runs behind the close request, so the first read often still says pending.
    while (!stopped && status.value === 'pending') {
      await new Promise((resolve) => setTimeout(resolve, 1500))
      const again = await api.get<ReviewPayload>(`/api/chat/sessions/${sessionId}/review`)
      apply(again)
    }
  } catch (err) {
    error.value = (err as Error).message
  }
}

function apply(got: ReviewPayload) {
  status.value = got.reviewStatus
  items.value = got.review?.items ?? []
  timeline.value = got.review?.timeline ?? []
  said.value = got.review?.said ?? []
  chunks.value = got.review?.chunks ?? []
  points.value = got.review?.goal?.points ?? []
  goalDone.value = got.review?.goal?.done ?? 0
  goalTotal.value = got.review?.goal?.total ?? 0
  stats.value = got.review?.stats ?? null
}

function cardFor(idx: number): number {
  return cardForTurn(items.value, idx)
}

function sayableUrl(text: string): string {
  return `/api/tts?rate=0.9&text=${encodeURIComponent(text)}`
}

// A read-back is scored against the recommended sentence, so a take is only worth keeping when the
// learner actually says it; a miss leaves the schedule untouched.
async function follow(index: number) {
  if (following.value !== null) return
  error.value = ''
  following.value = index
  try {
    if (!stream) stream = await openStream()
    recorder = recordSentence(stream)
    await recorder.start()
    followTimer = window.setTimeout(() => void stopFollow(), 12_000)
  } catch (err) {
    error.value = (err as Error).message
    following.value = null
  }
}

async function stopFollow() {
  const index = following.value
  const active = recorder
  if (index === null || !active) return
  window.clearTimeout(followTimer)
  following.value = null
  recorder = undefined
  const take = await active.stop()
  const form = new FormData()
  form.append('audio', take.blob, `clip.${take.ext}`)
  form.append('itemIndex', String(index))
  form.append('durationMs', String(take.durationMs))
  try {
    const got = await api.postForm<{ item: ReviewItem }>(
      `/api/chat/sessions/${sessionId}/retake`,
      form,
    )
    items.value = items.value.map((row, at) => (at === index ? got.item : row))
  } catch (err) {
    error.value = (err as Error).message
  }
}

onMounted(load)

onBeforeUnmount(() => {
  stopped = true
  window.clearTimeout(followTimer)
  recorder?.stop().catch(() => undefined)
  closeStream(stream)
})
</script>

<template>
  <SubPage title="对话报告" to="/">
    <p v-if="error" class="error">{{ error }}</p>
    <p v-if="status === 'pending'" class="muted">分析中…</p>
    <p v-else-if="status === 'failed'" class="muted">分析未完成，可稍后重试</p>

    <section v-if="goalTotal" class="block">
      <h2>目标 {{ goalDone }}/{{ goalTotal }}</h2>
      <ul class="points">
        <li v-for="(point, index) in points" :key="index" :class="{ done: point.done }">
          <span class="mark" aria-hidden="true">{{ point.done ? '✓' : '○' }}</span>
          <span>{{ point.en }}</span>
          <span v-if="point.zh" class="zh">{{ point.zh }}</span>
        </li>
      </ul>
    </section>

    <section v-if="timeline.length" class="block">
      <h2>这一场的轮次</h2>
      <div class="timeline">
        <button
          v-for="dot in timeline"
          :key="dot.idx"
          class="dot"
          type="button"
          :class="{ blocking: dot.blocking, goal: dot.goal }"
          :disabled="cardFor(dot.idx) < 0"
          :aria-label="`跳到第 ${dot.idx} 轮的表达建议`"
          @click="open = cardFor(dot.idx)"
        >
          {{ dot.idx }}
        </button>
      </div>
    </section>

    <section v-if="stats" class="block">
      <h2>开口量</h2>
      <p class="stat">
        说了 {{ stats.spokenSec }} 秒 · {{ stats.turns }} 轮 · 平均每轮 {{ stats.wordsPerTurn }} 词
      </p>
    </section>

    <!-- The list only exists once the analysis ran: an empty one while pending or failed would read
         as "nothing to fix", which is a verdict the page has not earned yet. -->
    <section v-if="status === 'ready'" class="block">
      <h2>表达建议</h2>
      <p v-if="items.length === 0" class="stat">这次没有需要纠正的句子。</p>
      <ol v-else class="cards">
        <li v-for="(item, index) in items" :key="index" class="card" :class="{ open: open === index, done: item.done }">
          <button
            class="card-head"
            type="button"
            :aria-expanded="open === index"
            @click="open = open === index ? -1 : index"
          >
            <span class="tag">原句</span>
            <span class="said">{{ item.span }}</span>
            <span class="chevron" aria-hidden="true">›</span>
          </button>
          <p class="line">
            <span class="tag rec">能说对</span>
            <span class="sayable">{{ item.sayable }}</span>
          </p>
          <template v-if="open === index">
            <p v-if="item.advanced" class="line">
              <span class="tag">更地道</span>
              <span class="sayable">{{ item.advanced }}</span>
            </p>
            <p class="why">{{ item.reasonZh }}</p>
            <div class="tools">
              <AudioButton
                class="play"
                round
                icon="speaker"
                :src="sayableUrl(item.sayable)"
                label="能说对"
              />
              <button
                class="follow"
                type="button"
                :disabled="item.done || (following !== null && following !== index)"
                @click="following === index ? stopFollow() : follow(index)"
              >
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <rect x="9" y="3" width="6" height="10" rx="3" />
                  <path d="M6 11a6 6 0 0 0 12 0" />
                  <path d="M12 17v3" />
                  <path d="M9.5 20h5" />
                </svg>
                <span>{{ item.done ? '已跟读' : following === index ? '停止并提交' : '跟读' }}</span>
              </button>
            </div>
          </template>
        </li>
      </ol>
    </section>

    <section v-if="said.length" class="block">
      <h2>说过的表达</h2>
      <ul class="chips">
        <li v-for="(line, index) in said" :key="index">{{ line }}</li>
      </ul>
    </section>

    <section v-if="chunks.length" class="block">
      <h2>已沉淀语块</h2>
      <ul class="chips">
        <li v-for="(line, index) in chunks" :key="index" class="chunk">
          <span>{{ line }}</span>
          <AudioButton round icon="speaker" :src="sayableUrl(line)" label="语块" />
        </li>
      </ul>
    </section>
  </SubPage>
</template>

<style scoped>
.muted,
.stat {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}

.error {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}

.block {
  padding: var(--space-3);
  border: 1px solid var(--c-border);
  border-radius: var(--radius-lg);
  background: var(--c-surface);
}

.block h2 {
  margin: 0 0 var(--space-2);
  font-size: 15px;
}

.points,
.cards,
.chips {
  margin: 0;
  padding: 0;
  list-style: none;
  font-size: 14px;
}

.points li {
  display: flex;
  gap: var(--space-2);
  padding: var(--space-1) 0;
}

.points li.done {
  color: var(--c-success);
}

.zh,
.why {
  color: var(--c-muted);
  font-size: 13px;
}

.cards {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.card {
  display: grid;
  gap: var(--space-1);
  padding-bottom: var(--space-3);
  border-bottom: 1px solid var(--c-border);
}

.card:last-child {
  padding-bottom: 0;
  border-bottom: 0;
}

.card.done .sayable {
  color: var(--c-success);
}

.card-head {
  display: flex;
  min-height: var(--tap);
  align-items: flex-start;
  gap: var(--space-2);
  padding: 0;
  border: 0;
  background: transparent;
  color: inherit;
  font-family: inherit;
  font-size: 14px;
  text-align: left;
}

.chevron {
  margin-left: auto;
  color: var(--c-muted);
  transition: transform 120ms ease;
}

.card.open .chevron {
  transform: rotate(90deg);
}

.timeline {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.dot {
  min-width: var(--tap);
  min-height: var(--tap);
  border: 1px solid var(--c-border);
  border-radius: 999px;
  background: var(--c-surface);
  color: var(--c-muted);
  font-family: inherit;
  font-size: 13px;
}

.dot.blocking {
  border-color: var(--c-danger);
  color: var(--c-danger);
}

.dot.goal {
  border-color: var(--c-success);
  color: var(--c-success);
}

.dot:disabled {
  opacity: 0.45;
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.chips li {
  padding: var(--space-1) var(--space-3);
  border-radius: 999px;
  background: #eef3ff;
  color: var(--c-text);
  font-size: 13px;
}

.chips li.chunk {
  display: inline-flex;
  align-items: center;
  gap: var(--space-1);
  padding-right: var(--space-1);
  background: var(--c-surface);
  border: 1px solid var(--c-border);
}

.chips li.chunk svg {
  width: 18px;
  height: 18px;
}

.tools {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.line {
  display: flex;
  align-items: flex-start;
  gap: var(--space-2);
  margin: 0;
}

.tag {
  flex: none;
  padding: 0 6px;
  border: 1px solid var(--c-border);
  border-radius: 4px;
  color: var(--c-muted);
  font-size: 11px;
  line-height: 1.6;
}

.tag.rec {
  color: var(--c-primary);
  border-color: var(--c-primary);
}

.said {
  color: var(--c-muted);
  line-height: 1.5;
}

.sayable {
  flex: 1;
  font-weight: 600;
  line-height: 1.5;
}

.play {
  flex: none;
  margin: calc(var(--space-1) * -1) 0;
}

.play :deep(.audio) {
  width: 32px;
  min-height: 32px;
}

.play :deep(svg) {
  width: 16px;
  height: 16px;
}

.why {
  margin: 0;
  color: var(--c-muted);
  font-size: 13px;
  line-height: 1.5;
}

.follow {
  display: inline-flex;
  justify-self: start;
  align-items: center;
  gap: 6px;
  min-height: 36px;
  margin-top: var(--space-1);
  padding: 0 var(--space-2);
  border: 0;
  border-radius: var(--radius);
  background: transparent;
  color: var(--c-muted);
  font-family: inherit;
  font-size: 13px;
}

.follow svg {
  width: 16px;
  height: 16px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.follow:disabled {
  opacity: 0.55;
}
</style>
