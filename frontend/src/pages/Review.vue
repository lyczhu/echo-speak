<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import AudioButton from '../components/AudioButton.vue'
import RecordButton from '../components/RecordButton.vue'
import { api } from '../lib/api'
import { reviewAdvanceBlocked } from '../lib/review'

// A review is one sentence at a time: hear it, say it back, find out whether it came back whole.
// The sentence stays hidden until it is graded, so saying it is recall rather than reading.
type ReviewTask = {
  done: boolean
  chunkId?: string
  textEn?: string
  audioUrl?: string
  audioUnavailable?: boolean
  remaining: number
}

type ReviewResult = {
  turnId: string
  transcript: string
  retellOk: boolean
  analyzePending: boolean
  assessmentSkipped?: boolean
  feedback: { type: string; reasonZh: string }[]
  remaining: number
}

const router = useRouter()

const task = ref<ReviewTask>()
const result = ref<ReviewResult>()
const loading = ref(false)
const busy = ref(false)
const failure = ref('')
// The clip is the primary action until something has been heard; saying a sentence you have not
// heard yet would not be a review.
const heard = ref(false)
// Counted so an empty queue can tell "nothing was due" from "the last one was just put back".
const reviewed = ref(0)
// The pronunciation score and the schedule move finish after the submit response.
const analyzing = ref(false)
let pollAlive = true
onUnmounted(() => {
  pollAlive = false
})

const done = computed(() => task.value?.done === true)
const remaining = computed(() => result.value?.remaining ?? task.value?.remaining ?? 0)
const reasons = computed(() => (result.value?.feedback ?? []).map((item) => item.reasonZh))

async function load() {
  result.value = undefined
  heard.value = false
  analyzing.value = false
  failure.value = ''
  loading.value = true
  try {
    task.value = await api.get<ReviewTask>('/api/review/next')
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

async function pollFeedback(turnId: string) {
  analyzing.value = true
  try {
    while (pollAlive) {
      const fb = await api.get<{
        analyzePending: boolean
        assessmentSkipped: boolean
        remaining: number
        items: { type: string; reasonZh: string }[]
      }>(`/api/turns/${turnId}/feedback`)
      if (!fb.analyzePending) {
        if (result.value?.turnId === turnId) {
          result.value.feedback = fb.items
          result.value.assessmentSkipped = fb.assessmentSkipped
          result.value.remaining = fb.remaining
          result.value.analyzePending = false
        }
        break
      }
      await new Promise((resolve) => setTimeout(resolve, 1500))
    }
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    analyzing.value = false
  }
}

async function onRecorded({ blob, ext, ms }: { blob: Blob; ext: string; ms: number }) {
  const chunkId = task.value?.chunkId
  if (!chunkId) return
  // An empty recording has nothing to transcribe, and the backend would answer with a 400 anyway.
  if (!blob.size) {
    failure.value = '没有录到声音，请再说一次'
    return
  }
  busy.value = true
  failure.value = ''
  const form = new FormData()
  form.set('audio', new File([blob], `clip.${ext}`, { type: blob.type }))
  form.set('chunkId', chunkId)
  form.set('durationMs', String(ms))
  try {
    result.value = await api.postForm<ReviewResult>('/api/review/turns', form)
    reviewed.value += 1
    if (result.value.analyzePending) void pollFeedback(result.value.turnId)
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    busy.value = false
  }
}

onMounted(load)
</script>

<template>
  <section class="review">
    <header class="top">
      <button class="back" type="button" aria-label="返回" @click="router.back()">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7" /></svg>
      </button>
      <h1>复习</h1>
      <span v-if="task && !done && remaining > 0" class="remaining">还剩 {{ remaining }} 句</span>
    </header>

    <p v-if="failure" class="failure">{{ failure }}</p>
    <p v-if="loading" class="loading">加载中…</p>
    <p v-if="busy && !result" class="progress-note">正在识别…</p>
    <p v-if="analyzing" class="progress-note">正在评测…</p>

    <template v-if="task">
      <article v-if="done" class="task">
        <p class="step">{{ reviewed ? '这一批复习完了' : '今天没有到期的句子' }}</p>
        <p class="hint">
          {{
            reviewed
              ? `刚才说回去 ${reviewed} 句，下一批到期会再出现在这里。`
              : '重说通过的句子会按间隔排期，到期了再回来。'
          }}
        </p>
      </article>

      <template v-else>
        <article v-if="!result" class="task">
          <p class="step">听一遍，再原样说回来</p>
          <p class="hint">不用赶速度，把句子说全就行</p>
          <template v-if="task.audioUnavailable">
            <p class="degraded">音频暂不可用，先看文字读一遍。</p>
            <p class="origin">{{ task.textEn }}</p>
          </template>
        </article>

        <template v-if="result">
          <article class="line">
            <p class="label">你说的</p>
            <p class="said">{{ result.transcript }}</p>
          </article>
          <article class="verdict" :class="{ hit: result.retellOk }">
            <p class="verdict-line">
              {{ result.retellOk ? '对上了，这句先放下' : '这次没接上，看一眼原句' }}
            </p>
            <template v-if="!result.retellOk && task.textEn">
              <p class="label">原文</p>
              <p class="origin">{{ task.textEn }}</p>
            </template>
          </article>
          <p v-if="reasons.length" class="score">{{ reasons.join('；') }}</p>
          <p v-if="result.assessmentSkipped" class="assessment-note">本次未评发音</p>
        </template>
      </template>
    </template>

    <div v-if="task" class="actions">
      <template v-if="done">
        <button class="primary" type="button" @click="router.replace('/')">回首页</button>
      </template>
      <template v-else-if="result">
        <AudioButton
          v-if="!task.audioUnavailable"
          :key="task.audioUrl"
          class="bar-audio"
          :src="task.audioUrl ?? ''"
        />
        <button
          class="primary"
          type="button"
          :disabled="reviewAdvanceBlocked(result, busy)"
          @click="load"
        >
          {{ remaining > 0 ? '下一句' : '复习完成' }}
        </button>
      </template>
      <template v-else>
        <AudioButton
          v-if="!task.audioUnavailable"
          :key="task.audioUrl"
          class="bar-audio"
          :src="task.audioUrl ?? ''"
          :primary="!heard"
          @started="heard = true"
        />
        <RecordButton
          :disabled="busy"
          :quiet="!heard && !task.audioUnavailable"
          @recorded="onRecorded"
        />
      </template>
    </div>
  </section>
</template>

<style scoped>
.review {
  /* Fills the shell so the action bar can sit at the bottom even on a short card. */
  flex: 1 0 auto;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  padding-bottom: 0;
}

.top {
  position: sticky;
  top: 0;
  z-index: 2;
  display: flex;
  align-items: center;
  gap: var(--space-2);
  margin: 0 calc(var(--space-4) * -1);
  padding: var(--space-2) var(--space-4);
  background: var(--c-bg);
}

.back {
  display: grid;
  width: var(--tap);
  height: var(--tap);
  place-items: center;
  border: 0;
  border-radius: 999px;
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

h1 {
  flex: 1;
  margin: 0;
  font-size: var(--font-title);
}

.remaining {
  color: var(--c-muted);
  font-size: var(--font-small);
}

.task {
  display: grid;
  gap: var(--space-3);
  padding: var(--space-4);
  border-radius: var(--radius-lg);
  background: var(--c-surface);
}

.step {
  margin: 0;
  font-size: var(--font-title);
  font-weight: 600;
}

.hint {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}

.line {
  display: grid;
  gap: var(--space-1);
  padding: var(--space-4);
  border-radius: var(--radius-lg);
  background: var(--c-surface);
}

.label {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}

.said {
  margin: 0;
}

.verdict {
  display: grid;
  gap: var(--space-1);
  padding: var(--space-4);
  border-left: 3px solid var(--c-danger);
  border-radius: var(--radius-lg);
  background: var(--c-surface);
}

.verdict.hit {
  border-left-color: var(--c-success);
}

.verdict-line {
  margin: 0;
}

.verdict:not(.hit) .verdict-line {
  color: var(--c-danger);
}

.origin {
  margin: 0;
  font-size: var(--font-title);
  line-height: 1.4;
}

.score {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}

.assessment-note {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}

.degraded {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}

.actions {
  position: sticky;
  bottom: 0;
  display: flex;
  gap: var(--space-3);
  margin: auto calc(var(--space-4) * -1) calc(var(--space-4) * -1);
  padding: var(--space-3) var(--space-4) calc(var(--space-3) + var(--safe-bottom));
  border-top: 1px solid var(--c-border);
  background: var(--c-surface);
}

.actions > * {
  flex: 1;
}

.actions .bar-audio {
  flex: 0 0 auto;
}

.primary {
  min-height: var(--tap-primary);
  border: 0;
  border-radius: 999px;
  background: var(--c-primary);
  color: #fff;
  font-family: inherit;
  font-size: var(--font-body);
}

.primary:disabled {
  opacity: 0.5;
}

.failure {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}

.loading {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}

.progress-note {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}
</style>
