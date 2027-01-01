<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import SceneDrawer from '../components/SceneDrawer.vue'
import { api } from '../lib/api'
import { levelLabel } from '../lib/level'

const router = useRouter()
const starting = ref(false)
const failure = ref('')
const level = ref<number>()
const spokenTodayMs = ref(0)
// One day metric on Home: the consecutive speaking streak, not a second rolling window.
const streakDays = ref(0)
const todayDone = ref(false)
// Due chunks are their own mode: the count decides whether an entry appears at all.
const due = ref(0)
// The server already knows what a slug-less start would open; say it before the tap.
const next = ref<{ titleZh: string; reasonZh: string; poolFallback: boolean } | null>(null)
// The scene is chosen in a drawer on this page; free chat needs no choice, so it starts on the tap.
const drawerOpen = ref(false)
const DAILY_GOAL_SECONDS = 60
const seconds = computed(() => Math.round(spokenTodayMs.value / 1000))
// The bar is a pace marker, not a score: cap it so an exceeded goal still reads as full.
const progress = computed(() =>
  Math.min(100, Math.round((seconds.value / DAILY_GOAL_SECONDS) * 100)),
)

onMounted(async () => {
  // A failed settings call must not trap the learner on a screen they cannot leave.
  const me = await api
    .get<{
      onboarded: boolean
      level: number
      spokenTodayMs: number
      todayDone: boolean
      streakDays: number
      dueChunks: number
      nextScenario: { titleZh: string; reasonZh: string; poolFallback: boolean } | null
    }>('/api/settings')
    .catch(() => null)
  if (me && !me.onboarded) router.replace('/onboard')
  level.value = me?.level
  spokenTodayMs.value = me?.spokenTodayMs ?? 0
  todayDone.value = me?.todayDone ?? false
  streakDays.value = me?.streakDays ?? 0
  due.value = me?.dueChunks ?? 0
  next.value = me?.nextScenario ?? null
})

// One tap, one scene. The server ranks the user's pool (due chunks, weakness, longest rest),
// so starting again after finishing is how a second scene is practiced.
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

function openSceneDrawer() {
  drawerOpen.value = true
}

function startFreeChat() {
  router.push({ path: '/chat', query: { mode: 'free' } })
}

function startRoleplay(slug: string) {
  drawerOpen.value = false
  router.push({ path: '/chat', query: { mode: 'roleplay', scenario: slug } })
}
</script>

<template>
  <section class="home">
    <header class="head">
      <div class="top">
        <h1>今天</h1>
        <span v-if="level" class="level">{{ levelLabel(level) }}</span>
      </div>
      <p class="muted">今日 {{ todayDone ? 1 : 0 }}/1 · 连续 {{ streakDays }} 天</p>
    </header>

    <div class="stage">
      <article class="card">
        <div class="metric">
          <p class="label">今天开口</p>
          <p class="figure">
            <strong>{{ seconds }}</strong>
            <span>秒 / 目标 {{ DAILY_GOAL_SECONDS }} 秒</span>
          </p>
        </div>

        <div
          class="progress"
          role="progressbar"
          :aria-valuenow="progress"
          aria-valuemin="0"
          aria-valuemax="100"
          :aria-label="`今日开口 ${seconds} 秒，目标 ${DAILY_GOAL_SECONDS} 秒`"
        >
          <span :style="{ width: `${progress}%` }"></span>
        </div>

        <ol class="steps">
          <li>
            <span class="dot">听</span>
            <small>听懂</small>
          </li>
          <li class="arrow" aria-hidden="true">→</li>
          <li>
            <span class="dot">说</span>
            <small>回答</small>
          </li>
          <li class="arrow" aria-hidden="true">→</li>
          <li>
            <span class="dot">改</span>
            <small>重说</small>
          </li>
        </ol>
      </article>
    </div>

    <div class="actions">
      <!-- A review is not a scene: it only says back sentences the learner already produced. -->
      <RouterLink v-if="due > 0" class="review" to="/review">
        <span>复习 {{ due }} 句</span>
        <span class="chevron" aria-hidden="true">›</span>
      </RouterLink>
      <p class="chat-label">对话练习</p>
      <div class="chat-row">
        <button class="chat-card" type="button" @click="openSceneDrawer">场景演练</button>
        <button class="chat-card" type="button" @click="startFreeChat">自由对话</button>
      </div>
      <SceneDrawer :open="drawerOpen" @close="drawerOpen = false" @start="startRoleplay" />
      <button class="primary" type="button" :disabled="starting" @click="start">
        <strong>{{ starting ? '正在准备…' : '开始练习' }}</strong>
        <small v-if="next">{{ next.titleZh }}</small>
        <small v-else>一个场景 · 听 → 答 → 改后说</small>
      </button>
      <p v-if="failure" class="failure">{{ failure }}</p>
    </div>
  </section>
</template>

<style scoped>
.home {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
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
  font-size: 30px;
  font-weight: 700;
}

.level {
  padding: 3px 10px;
  border: 1px solid var(--c-border);
  border-radius: 999px;
  background: var(--c-surface);
  color: var(--c-muted);
  font-size: 13px;
}

.muted {
  margin: 6px 0 0;
  color: var(--c-muted);
  font-size: 13px;
}

.stage {
  flex: 1;
  display: flex;
  align-items: center;
  padding: var(--space-3) 0;
}

.card {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  padding: var(--space-4);
  border: 1px solid var(--c-border);
  border-radius: var(--radius-lg);
  background: var(--c-surface);
  box-shadow: 0 8px 24px rgb(22 24 29 / 6%);
}

.label {
  margin: 0;
  color: var(--c-muted);
  font-size: 13px;
}

.figure {
  display: flex;
  align-items: baseline;
  gap: 6px;
  margin: 2px 0 0;
}

.figure strong {
  font-size: 42px;
  font-weight: 700;
  line-height: 1;
}

.figure span {
  color: var(--c-muted);
  font-size: 14px;
}

.progress {
  height: 6px;
  overflow: hidden;
  border-radius: 999px;
  background: #e9edf3;
}

.progress span {
  display: block;
  height: 100%;
  border-radius: 999px;
  background: var(--c-primary);
}

.steps {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 0;
  padding: 2px 4px 0;
  list-style: none;
}

.steps li {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  width: 76px;
}

.steps li.arrow {
  width: auto;
  color: #c3c8cf;
  font-size: 14px;
}

.dot {
  display: grid;
  width: 40px;
  height: 40px;
  place-items: center;
  border-radius: 50%;
  background: #eef3ff;
  color: var(--c-primary);
  font-size: 15px;
  font-weight: 600;
}

.steps small {
  color: var(--c-muted);
  font-size: 12px;
}

.actions {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  padding-bottom: var(--space-2);
}

.review {
  display: flex;
  min-height: var(--tap);
  align-items: center;
  justify-content: space-between;
  padding: 0 4px;
  color: var(--c-muted);
  font-size: 14px;
  text-decoration: none;
}

.chevron {
  font-size: 18px;
  line-height: 1;
}

.primary {
  display: flex;
  min-height: 64px;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 1px;
  border: 0;
  border-radius: var(--radius-lg);
  background: var(--c-primary);
  color: #fff;
  font-family: inherit;
  box-shadow: 0 6px 16px rgb(47 111 237 / 28%);
}

.primary strong {
  font-size: 18px;
  font-weight: 600;
}

.primary small {
  color: rgb(255 255 255 / 78%);
  font-size: 12px;
}

.primary:disabled {
  opacity: 0.5;
}

.failure {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}

/* The conversation entries sit above the primary action, which stays the last and largest thing on
   the screen: as stacked links below it they made the page read as four equal choices. */
.chat-label {
  margin: var(--space-2) 0 0;
  color: var(--c-muted);
  font-size: 13px;
}

.chat-row {
  display: flex;
  gap: var(--space-2);
  margin-bottom: var(--space-2);
}

.chat-card {
  display: flex;
  flex: 1;
  align-items: center;
  justify-content: center;
  min-height: var(--tap);
  border: 1px solid var(--c-border);
  border-radius: 999px;
  background: var(--c-surface);
  color: var(--c-text);
  font-family: inherit;
  font-size: 15px;
  text-decoration: none;
}
</style>
