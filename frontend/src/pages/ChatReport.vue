<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import AudioButton from '../components/AudioButton.vue'
import SubPage from '../components/SubPage.vue'
import { api } from '../lib/api'
import { closeStream, openStream, recordSentence } from '../lib/chatAudio'

type ReviewItem = {
  span: string
  sayable: string
  reasonZh: string
  done: boolean
}

type GoalPoint = { en: string; zh?: string; done: boolean }

type Stats = { turns: number; spokenSec: number; wordsPerTurn: number }

type ReviewPayload = {
  reviewStatus: string
  review: {
    items?: ReviewItem[]
    stats?: Stats
    goal?: { done?: number; total?: number; points?: GoalPoint[] }
  } | null
}

const route = useRoute()
const sessionId = String(route.params.sessionId)

const status = ref('pending')
const items = ref<ReviewItem[]>([])
const points = ref<GoalPoint[]>([])
const goalDone = ref(0)
const goalTotal = ref(0)
const stats = ref<Stats | null>(null)
const error = ref('')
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
  points.value = got.review?.goal?.points ?? []
  goalDone.value = got.review?.goal?.done ?? 0
  goalTotal.value = got.review?.goal?.total ?? 0
  stats.value = got.review?.stats ?? null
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

    <section v-if="stats" class="block">
      <h2>开口量</h2>
      <p class="stat">
        说了 {{ stats.spokenSec }} 秒 · {{ stats.turns }} 轮 · 平均每轮 {{ stats.wordsPerTurn }} 词
      </p>
    </section>

    <section class="block">
      <h2>值得再说的句子</h2>
      <p v-if="items.length === 0" class="stat">这次没有需要纠正的句子。</p>
      <ol v-else class="items">
        <li v-for="(item, index) in items" :key="index" class="item" :class="{ done: item.done }">
          <p class="line">
            <span class="tag">原句</span>
            <span class="said">{{ item.span }}</span>
          </p>
          <p class="line">
            <span class="tag rec">推荐</span>
            <span class="sayable">{{ item.sayable }}</span>
            <AudioButton
              class="play"
              round
              icon="speaker"
              :src="sayableUrl(item.sayable)"
              label="推荐句"
            />
          </p>
          <p class="why">{{ item.reasonZh }}</p>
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
        </li>
      </ol>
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
.items {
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

.items li {
  margin-bottom: var(--space-3);
}

.item {
  display: grid;
  gap: var(--space-1);
  padding-bottom: var(--space-3);
  border-bottom: 1px solid var(--c-border);
}

.item:last-child {
  padding-bottom: 0;
  border-bottom: 0;
}

.item.done .sayable {
  color: var(--c-success);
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
