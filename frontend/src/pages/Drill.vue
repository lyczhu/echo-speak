<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AudioButton from '../components/AudioButton.vue'
import FeedbackCard from '../components/FeedbackCard.vue'
import RecordButton from '../components/RecordButton.vue'
import { api } from '../lib/api'
import { STEPS, progressOf } from '../lib/steps'
import { retellVerdict, showsPrompt } from '../lib/turn'

type Task = {
  kind: 'listen_retell' | 'speak_answer' | 'repeat_after' | 'settle'
  promptText: string
  hintZh: string
  aiAudioUrl: string
  difficulty: number
}

type FeedbackItem = {
  type: string
  severity: string
  sayableVersion: string
  reasonZh: string
}

type TurnResult = {
  turnId: string
  transcript: string
  // Only a listening turn reports what was played and whether the retell caught it.
  targetText?: string | null
  retellOk?: boolean | null
  // The answer turn reports when the question was read back instead of answered.
  echo?: boolean
  // What the repeat turn would work on; empty when there is nothing left to fix.
  repeatTarget?: string | null
  analyzePending: boolean
  feedback: FeedbackItem[]
}

const route = useRoute()
const router = useRouter()

// A new sessionId on the same route reuses this component, so the id has to be reactive;
// otherwise the 15-minute mode keeps drilling the first scene.
const sessionId = computed(() => String(route.params.sessionId))

const task = ref<Task>()
const result = ref<TurnResult>()
// The next task arrives over the wire; until it does, the previous turn's audio must not stay
// clickable, or the learner hears the last clip and it cuts off when the new one replaces it.
const loading = ref(false)
const busy = ref(false)
const failure = ref('')
// The listening turn starts with nothing heard, so the clip is the primary action until it plays.
const heard = ref(false)
// The question is hidden on the answer turn; showing it is a deliberate crutch, not the default.
const revealed = ref(false)

const showsTaskPrompt = computed(() => !task.value || showsPrompt(task.value.kind))
const progress = computed(() => progressOf(task.value?.kind ?? 'listen_retell'))
const isListen = computed(() => task.value?.kind === 'listen_retell')
const isAnswer = computed(() => task.value?.kind === 'speak_answer')
const isRepeat = computed(() => task.value?.kind === 'repeat_after')
const isSettle = computed(() => task.value?.kind === 'settle')
const listenPending = computed(() => isListen.value && !heard.value)
// A session ends on the repeat turn, or on an answer that left nothing worth repeating.
const canFinish = computed(() => {
  if (isRepeat.value) return true
  return isAnswer.value && Boolean(result.value) && !result.value?.repeatTarget
})

function readQueue(): string[] {
  try {
    return JSON.parse(sessionStorage.getItem('drillQueue') || '[]') as string[]
  } catch {
    return []
  }
}

const queue = ref(readQueue())

watch(sessionId, load, { immediate: true })

async function load() {
  task.value = undefined
  result.value = undefined
  heard.value = false
  revealed.value = false
  failure.value = ''
  loading.value = true
  try {
    task.value = await api.get<Task>(`/api/sessions/${sessionId.value}/next`)
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

// The repeat turn can be taken again: the sentence is still what the feedback asked for, and the
// server accepts another take against the same target.
function retry() {
  result.value = undefined
  failure.value = ''
}

async function nextSession() {
  busy.value = true
  failure.value = ''
  try {
    await api.patch(`/api/sessions/${sessionId.value}`, {})
    const rest = queue.value.slice(1)
    if (rest.length === 0) {
      sessionStorage.removeItem('drillQueue')
      queue.value = []
      router.replace('/')
      return
    }
    queue.value = rest
    sessionStorage.setItem('drillQueue', JSON.stringify(rest))
    const { sessionId: nextId } = await api.post<{ sessionId: string }>('/api/sessions', {
      scenarioSlug: rest[0],
    })
    router.replace(`/drill/${nextId}`)
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    busy.value = false
  }
}

// Two taps in one session drop the level immediately; the server decides, the page reloads.
async function misunderstood() {
  busy.value = true
  try {
    await api.post<{ difficulty: number }>(`/api/sessions/${sessionId.value}/misunderstood`, {})
    await load()
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    busy.value = false
  }
}

async function onRecorded({ blob, ext, ms }: { blob: Blob; ext: string; ms: number }) {
  if (!task.value) return
  // An empty recording has nothing to transcribe; sending it would only reach the providers as a
  // zero-byte file and come back as a server error.
  if (!blob.size) {
    failure.value = '没有录到声音，请再说一次'
    return
  }
  busy.value = true
  failure.value = ''
  const form = new FormData()
  form.set('audio', new File([blob], `clip.${ext}`, { type: blob.type }))
  form.set('sessionId', sessionId.value)
  form.set('kind', task.value.kind)
  form.set('durationMs', String(ms))
  try {
    result.value = await api.postForm<TurnResult>('/api/turns', form)
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="drill">
    <header class="top">
      <button class="back" type="button" aria-label="返回" @click="router.back()">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7" /></svg>
      </button>
      <ol
        class="steps"
        :aria-label="isSettle ? '已完成' : `第 ${progress.index + 1} 步，共 ${progress.total} 步`"
      >
        <li
          v-for="(step, index) in STEPS"
          :key="step.kind"
          :class="{ done: index < progress.index, current: index === progress.index }"
        />
      </ol>
      <span class="level">D{{ task?.difficulty ?? '-' }}</span>
      <button
        v-if="isListen && !result"
        class="quiet"
        type="button"
        :disabled="busy"
        @click="misunderstood"
      >
        听不懂
      </button>
    </header>

    <p v-if="failure" class="failure">{{ failure }}</p>
    <p v-if="loading" class="loading">加载中…</p>

    <template v-if="task">
      <!-- The listening and answer cards hold nothing once answered: the result says what
           happened, and the sentence to copy belongs only to the repeat turn. -->
      <article v-if="!result || showsTaskPrompt" class="task">
        <p class="step">{{ progress.label }}</p>
        <h2 v-if="showsTaskPrompt" class="sayable">{{ task.promptText }}</h2>
        <template v-else-if="isAnswer">
          <p class="hint">{{ task.hintZh }}</p>
          <p v-if="revealed" class="question">{{ task.promptText }}</p>
          <button v-else class="quiet" type="button" @click="revealed = true">看一下问题</button>
          <p v-if="revealed" class="hint">看着问题容易变成念句子，能自己答就先别看</p>
        </template>
        <p v-else class="hint">{{ task.hintZh }}</p>
      </article>

      <template v-if="result">
        <article class="line">
          <p class="label">你说的</p>
          <p class="said">{{ result.transcript }}</p>
        </article>
        <p v-if="result.echo" class="echo">
          这像是在重复我的问题。用一句自己的话回答它，语法不完美也没关系。
        </p>
        <p v-if="result.analyzePending" class="pending">
          本次只保存了录音，反馈稍后重算，可以继续下一句。
        </p>
        <template v-if="isListen">
          <article class="verdict" :class="{ hit: result.retellOk }">
            <p class="verdict-line">{{ retellVerdict(Boolean(result.retellOk)) }}</p>
            <template v-if="result.targetText">
              <p class="label">原文</p>
              <p class="origin">{{ result.targetText }}</p>
            </template>
          </article>
        </template>
        <template v-else>
          <FeedbackCard v-for="(item, index) in result.feedback" :key="index" :item="item" />
          <button
            v-if="isRepeat"
            class="quiet"
            type="button"
            :disabled="busy"
            @click="retry"
          >
            再说一遍
          </button>
        </template>
      </template>
    </template>

    <div v-if="task" class="actions">
      <template v-if="isSettle">
        <button class="primary" type="button" :disabled="busy" @click="nextSession">
          完成本次练习
        </button>
      </template>
      <template v-else-if="!result">
        <AudioButton
          :key="task.aiAudioUrl"
          class="bar-audio"
          :src="task.aiAudioUrl"
          :primary="listenPending"
          @started="heard = true"
        />
        <RecordButton :disabled="busy" :quiet="listenPending" @recorded="onRecorded" />
      </template>
      <template v-else>
        <AudioButton v-if="isRepeat" :key="task.aiAudioUrl" class="bar-audio" :src="task.aiAudioUrl" />
        <button class="primary" type="button" :disabled="busy" @click="canFinish ? nextSession() : load()">
          {{ canFinish ? '完成本次练习' : '下一步' }}
        </button>
      </template>
    </div>
  </section>
</template>

<style scoped>
.drill {
  display: grid;
  gap: var(--space-3);
  /* Clears the fixed action bar so the last card is not hidden behind it. */
  padding-bottom: calc(96px + var(--safe-bottom));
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

.steps {
  display: flex;
  flex: 1;
  gap: var(--space-1);
  margin: 0;
  padding: 0;
  list-style: none;
}

.steps li {
  flex: 1;
  height: 4px;
  border-radius: 2px;
  background: var(--c-border);
}

.steps li.done {
  background: var(--c-primary);
  opacity: 0.4;
}

.steps li.current {
  background: var(--c-primary);
}

.level {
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
  color: var(--c-muted);
  font-size: var(--font-small);
}

.sayable {
  margin: 0;
  font-size: var(--font-sayable);
  font-weight: 600;
  line-height: 1.4;
}

.hint {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}

.quiet {
  justify-self: start;
  min-height: var(--tap);
  padding: 0 var(--space-3);
  border: 1px solid var(--c-border);
  border-radius: var(--radius);
  background: transparent;
  color: var(--c-muted);
  font-family: inherit;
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

.question {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-title);
  line-height: 1.4;
}

.echo {
  margin: 0;
  padding: var(--space-4);
  border-left: 3px solid var(--c-danger);
  border-radius: var(--radius-lg);
  background: var(--c-surface);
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

.pending {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}

.actions {
  position: fixed;
  right: 0;
  bottom: 0;
  left: 0;
  display: flex;
  gap: var(--space-3);
  max-width: 560px;
  margin: 0 auto;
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
</style>
