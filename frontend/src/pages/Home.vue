<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '../lib/api'

const router = useRouter()
const starting = ref(false)
const failure = ref('')
const level = ref<number>()
const spokenTodayMs = ref<number>()
// Due chunks are their own mode: the count decides whether an entry appears at all.
const due = ref(0)

// 15-minute mode is three scenes back to back; the queue is what tells Drill which scene follows.
const LONG_QUEUE = ['daily.greeting', 'dev.standup', 'job.self_intro']

onMounted(async () => {
  // A failed settings call must not trap the learner on a screen they cannot leave.
  const me = await api
    .get<{
      onboarded: boolean
      level: number
      spokenTodayMs: number
      dueChunks: number
    }>('/api/settings')
    .catch(() => null)
  if (me && !me.onboarded) router.replace('/onboard')
  level.value = me?.level
  spokenTodayMs.value = me?.spokenTodayMs
  due.value = me?.dueChunks ?? 0
})

async function start(minutes: 5 | 15) {
  starting.value = true
  failure.value = ''
  const queue = minutes === 15 ? [...LONG_QUEUE] : ['daily.greeting']
  sessionStorage.setItem('drillQueue', JSON.stringify(queue))
  try {
    const { sessionId } = await api.post<{ sessionId: string }>('/api/sessions', {
      scenarioSlug: queue[0],
    })
    router.push(`/drill/${sessionId}`)
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    starting.value = false
  }
}
</script>

<template>
  <section class="home">
    <header class="head">
      <h1>今天说两句</h1>
      <p class="muted">
        <template v-if="level">
          档 D{{ level }} · 今天开口 {{ Math.round((spokenTodayMs ?? 0) / 1000) }} 秒
        </template>
        <template v-else>连续两三个场景，比刷一遍更能开口。</template>
      </p>
    </header>

    <button class="entry primary" type="button" :disabled="starting" @click="start(5)">
      <span class="entry-text">
        <strong>5 分钟</strong>
        <small>一个场景走完听 → 说 → 重说</small>
      </span>
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7" /></svg>
    </button>

    <button class="entry" type="button" :disabled="starting" @click="start(15)">
      <span class="entry-text">
        <strong>15 分钟</strong>
        <small>连续三个场景，随时可以停</small>
      </span>
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7" /></svg>
    </button>

    <!-- Review is not a scene: it only says back sentences the learner already produced. -->
    <RouterLink v-if="due > 0" class="entry review" to="/review">
      <span class="entry-text">
        <strong>复习 {{ due }} 句</strong>
        <small>到期语块，听一遍原样说回来</small>
      </span>
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7" /></svg>
    </RouterLink>

    <p v-if="failure" class="failure">{{ failure }}</p>
  </section>
</template>

<style scoped>
.home {
  display: grid;
  gap: var(--space-3);
}

.head {
  margin-bottom: var(--space-2);
}

h1 {
  margin: 0;
  font-size: var(--font-title);
}

.muted {
  margin: var(--space-1) 0 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}

.entry {
  display: flex;
  min-height: 88px;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-4);
  border: 1px solid var(--c-border);
  border-radius: var(--radius-lg);
  background: var(--c-surface);
  color: var(--c-text);
  font-family: inherit;
  text-align: left;
  text-decoration: none;
}

.entry-text {
  display: grid;
  flex: 1;
  gap: 2px;
}

.entry-text strong {
  font-size: var(--font-title);
  font-weight: 600;
}

.entry-text small {
  color: var(--c-muted);
  font-size: var(--font-small);
}

.entry svg {
  width: 20px;
  height: 20px;
  fill: none;
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.entry.primary {
  border-color: transparent;
  background: var(--c-primary);
  color: #fff;
}

/* The review card is an exit from drilling, not a third session length. */
.entry.review strong {
  font-size: var(--font-body);
}

.entry.primary small {
  color: rgb(255 255 255 / 78%);
}

.entry:disabled {
  opacity: 0.5;
}

.failure {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}
</style>
