<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '../lib/api'

const router = useRouter()
const starting = ref(false)
const failure = ref('')
const level = ref<number>()
const spokenTodayMs = ref(0)
const activeDays = ref(0)
// Due chunks are their own mode: the count decides whether an entry appears at all.
const due = ref(0)

onMounted(async () => {
  // A failed settings call must not trap the learner on a screen they cannot leave.
  const me = await api
    .get<{
      onboarded: boolean
      level: number
      spokenTodayMs: number
      activeDaysLastWeek: number
      dueChunks: number
    }>('/api/settings')
    .catch(() => null)
  if (me && !me.onboarded) router.replace('/onboard')
  level.value = me?.level
  spokenTodayMs.value = me?.spokenTodayMs ?? 0
  activeDays.value = me?.activeDaysLastWeek ?? 0
  due.value = me?.dueChunks ?? 0
})

// One tap, one scene. The server picks the scene left alone the longest, so starting again after
// finishing is how a second scene is practiced.
async function start() {
  starting.value = true
  failure.value = ''
  try {
    const { sessionId } = await api.post<{ sessionId: string }>('/api/sessions', {})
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
      <div class="top">
        <h1>今天</h1>
        <span v-if="level" class="level">D{{ level }}</span>
      </div>
      <p class="muted">
        今天开口 {{ Math.round(spokenTodayMs / 1000) }} 秒<template v-if="activeDays > 0">
          · 近 7 天 {{ activeDays }} 天开口</template>
      </p>
    </header>

    <button class="entry primary" type="button" :disabled="starting" @click="start">
      <span class="entry-text">
        <strong>{{ starting ? '正在准备…' : '开始练习' }}</strong>
        <small>一个场景，听 → 答 → 改后再说</small>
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

.top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
}

h1 {
  margin: 0;
  font-size: var(--font-title);
}

.level {
  padding: 2px var(--space-2);
  border-radius: 999px;
  background: var(--c-surface);
  color: var(--c-muted);
  font-size: var(--font-small);
}

.muted {
  margin: var(--space-1) 0 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}

.entry {
  display: flex;
  min-height: 80px;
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

/* The start card is the only way into a session, so it is bigger than the review exit. */
.entry.primary {
  min-height: 104px;
  border-color: transparent;
  background: var(--c-primary);
  color: #fff;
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

.entry.primary small {
  color: rgb(255 255 255 / 78%);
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

.entry:disabled {
  opacity: 0.5;
}

.failure {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}
</style>
