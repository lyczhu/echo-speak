<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '../lib/api'

const router = useRouter()
const starting = ref(false)
const failure = ref('')

// 15-minute mode is three scenes back to back; the queue is what tells Drill which scene follows.
const LONG_QUEUE = ['daily.greeting', 'dev.standup', 'job.self_intro']

onMounted(async () => {
  // A failed settings call must not trap the learner on a screen they cannot leave.
  const me = await api
    .get<{ onboarded: boolean }>('/api/settings')
    .catch(() => ({ onboarded: true }))
  if (!me.onboarded) router.replace('/onboard')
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
    <h1>今天说两句</h1>
    <p class="muted">连续两三个场景，比刷一遍更能开口。</p>
    <button class="primary" type="button" :disabled="starting" @click="start(5)">
      5 分钟 · 一个场景
    </button>
    <button class="secondary" type="button" :disabled="starting" @click="start(15)">
      15 分钟 · 连续三个
    </button>
    <p v-if="failure" class="failure">{{ failure }}</p>
  </section>
</template>

<style scoped>
.home {
  display: grid;
  gap: var(--space-3);
}

h1 {
  margin: 0;
  font-size: var(--font-title);
}

.muted {
  margin: 0 0 var(--space-2);
  color: var(--c-muted);
  font-size: var(--font-small);
}

.primary,
.secondary {
  min-height: var(--tap);
  border-radius: var(--radius);
  font-family: inherit;
  font-size: var(--font-body);
}

.primary {
  border: 0;
  background: var(--c-primary);
  color: #fff;
}

.secondary {
  border: 1px solid var(--c-border);
  background: var(--c-surface);
  color: var(--c-text);
}

.primary:disabled,
.secondary:disabled {
  opacity: 0.5;
}

.failure {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}
</style>
