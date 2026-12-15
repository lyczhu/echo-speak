<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { api } from '../lib/api'

type LevelEvent = { fromLevel: number; toLevel: number; reason: string }

// No default: a placeholder level would flash the wrong difficulty before the server answers.
const level = ref<number>()
const history = ref<LevelEvent[]>([])
const spokenTodayMs = ref(0)
const activeDays = ref(0)
const busy = ref(false)
const failure = ref('')

// The level event stores the tap itself as the reason, so the keys are the two manual choices,
// not the "manual" source.
const REASON: Record<string, string> = {
  too_hard: '觉得太难，手动降档',
  too_easy: '觉得太简单，手动升档',
  auto_up: '连续两次通过，自动升档',
  auto_down: '这次没听懂，自动降档',
  self_select: '首次自选',
  'skipped, default D1': '跳过，默认从 D1 开始',
}

async function refresh() {
  try {
    const data = await api.get<{
      level: number
      history: LevelEvent[]
      spokenTodayMs: number
      activeDaysLastWeek: number
    }>('/api/settings')
    level.value = data.level
    history.value = data.history
    spokenTodayMs.value = data.spokenTodayMs
    activeDays.value = data.activeDaysLastWeek
  } catch (err) {
    failure.value = (err as Error).message
  }
}

onMounted(refresh)

async function adjust(kind: 'too_hard' | 'too_easy') {
  busy.value = true
  failure.value = ''
  try {
    await api.patch<{ level: number }>('/api/settings', { manual: kind })
    // The change writes a level event, so the history has to come from the server again.
    await refresh()
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="settings">
    <h1>开口量</h1>
    <p class="stat">今天说了 {{ Math.round(spokenTodayMs / 1000) }} 秒</p>
    <p class="stat">最近一周练了 {{ activeDays }} 天</p>

    <h1>难度</h1>
    <p class="stat">当前表达档 D{{ level ?? '-' }}</p>
    <div class="row">
      <button class="ghost" type="button" :disabled="busy" @click="adjust('too_hard')">太难</button>
      <button class="ghost" type="button" :disabled="busy" @click="adjust('too_easy')">
        太简单
      </button>
    </div>

    <h1>变更历史</h1>
    <p v-if="history.length === 0" class="empty">还没有调整过档位。</p>
    <ul v-else>
      <li v-for="(event, index) in history" :key="index">
        <span class="moved">D{{ event.fromLevel }} → D{{ event.toLevel }}</span>
        <small>{{ REASON[event.reason] ?? event.reason }}</small>
      </li>
    </ul>

    <p v-if="failure" class="failure">{{ failure }}</p>
  </section>
</template>

<style scoped>
.settings {
  display: grid;
  gap: var(--space-2);
}

h1 {
  margin: var(--space-2) 0 0;
  font-size: var(--font-title);
}

.stat {
  margin: 0;
}

.row {
  display: flex;
  gap: var(--space-2);
}

.ghost {
  flex: 1;
  min-height: var(--tap);
  border: 1px solid var(--c-border);
  border-radius: var(--radius);
  background: var(--c-surface);
  color: var(--c-text);
  font-family: inherit;
  font-size: var(--font-body);
}

.ghost:disabled {
  opacity: 0.5;
}

ul {
  display: grid;
  gap: var(--space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

li {
  display: grid;
  gap: 2px;
  padding: var(--space-3);
  border-radius: var(--radius);
  background: var(--c-surface);
}

.moved {
  font-size: var(--font-body);
}

small,
.empty {
  color: var(--c-muted);
  font-size: var(--font-small);
}

.empty {
  margin: 0;
}

.failure {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}
</style>
