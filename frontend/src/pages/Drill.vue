<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import FeedbackCard from '../components/FeedbackCard.vue'
import RecordButton from '../components/RecordButton.vue'
import { api } from '../lib/api'
import { retellVerdict, showsPrompt } from '../lib/turn'

type Task = {
  kind: 'listen_retell' | 'speak_answer' | 'repeat_after'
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
const busy = ref(false)
const failure = ref('')

const showsTaskPrompt = computed(() => !task.value || showsPrompt(task.value.kind))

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
  result.value = undefined
  failure.value = ''
  try {
    task.value = await api.get<Task>(`/api/sessions/${sessionId.value}/next`)
  } catch (err) {
    failure.value = (err as Error).message
  }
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
      <button class="back" type="button" @click="router.back()">返回</button>
      <span class="level">D{{ task?.difficulty ?? '-' }}</span>
    </header>

    <p v-if="failure" class="failure">{{ failure }}</p>

    <template v-if="task">
      <p v-if="!showsTaskPrompt && !result" class="listen-hint">{{ task.hintZh }}</p>
      <h2 v-if="showsTaskPrompt">{{ task.promptText }}</h2>
      <audio v-if="task.aiAudioUrl" :src="task.aiAudioUrl" controls preload="auto" />
      <p v-if="showsTaskPrompt" class="hint">{{ task.hintZh }}</p>
      <button
        v-if="task.kind === 'listen_retell' && !result"
        class="ghost"
        type="button"
        :disabled="busy"
        @click="misunderstood"
      >
        听不懂
      </button>
    </template>

    <RecordButton v-if="!result" :disabled="busy" @recorded="onRecorded" />

    <template v-else>
      <p class="said">你说：{{ result.transcript }}</p>
      <p v-if="result.analyzePending" class="pending">
        本次只保存了录音，反馈稍后重算，可以继续下一句。
      </p>
      <template v-if="task?.kind === 'listen_retell'">
        <p class="verdict" :class="{ hit: result.retellOk }">
          {{ retellVerdict(Boolean(result.retellOk)) }}
        </p>
        <p v-if="result.targetText" class="origin">原文：{{ result.targetText }}</p>
      </template>
      <template v-else>
        <FeedbackCard v-for="(item, index) in result.feedback" :key="index" :item="item" />
      </template>
      <button
        v-if="task?.kind === 'repeat_after'"
        class="primary"
        type="button"
        :disabled="busy"
        @click="nextSession"
      >
        完成本次练习
      </button>
      <button v-else class="primary" type="button" :disabled="busy" @click="load">下一步</button>
    </template>
  </section>
</template>

<style scoped>
.drill {
  display: grid;
  gap: var(--space-3);
}

.top {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.back {
  min-height: var(--tap);
  padding: 0 var(--space-2);
  border: 0;
  background: transparent;
  color: var(--c-muted);
  font-family: inherit;
  font-size: var(--font-small);
}

.level {
  color: var(--c-muted);
  font-size: var(--font-small);
}

h2 {
  margin: 0;
  font-size: var(--font-title);
  line-height: 1.35;
}

audio {
  width: 100%;
}

.hint {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}

.listen-hint {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-title);
  line-height: 1.35;
}

.said {
  margin: 0;
  padding: var(--space-3);
  border-radius: var(--radius);
  background: var(--c-surface);
}

.verdict {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}

.verdict.hit {
  color: var(--c-primary);
}

.origin {
  margin: 0;
  padding: var(--space-3);
  border-left: 3px solid var(--c-border);
  color: var(--c-muted);
  font-size: var(--font-body);
}

.pending {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}

.primary {
  min-height: var(--tap);
  border: 0;
  border-radius: var(--radius);
  background: var(--c-primary);
  color: #fff;
  font-family: inherit;
  font-size: var(--font-body);
}

.ghost {
  min-height: var(--tap);
  border: 1px solid currentColor;
  border-radius: var(--radius);
  background: transparent;
  color: var(--c-muted);
  font-family: inherit;
  font-size: var(--font-small);
}

.primary:disabled,
.ghost:disabled {
  opacity: 0.5;
}

.failure {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}
</style>
