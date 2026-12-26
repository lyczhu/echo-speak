<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import SubPage from '../components/SubPage.vue'
import { api } from '../lib/api'
import { LEVEL_DESCRIPTIONS, levelLabel, movedLabel, reasonLabel, type LevelEvent } from '../lib/level'

const router = useRouter()
const level = ref<number>()
const speakingLevel = ref<number>()
const history = ref<LevelEvent[]>([])
const busy = ref(false)
const failure = ref('')

async function refresh() {
  try {
    const data = await api.get<{ level: number; speakingLevel: number; history: LevelEvent[] }>(
      '/api/settings',
    )
    level.value = data.level
    speakingLevel.value = data.speakingLevel
    history.value = data.history
  } catch (err) {
    failure.value = (err as Error).message
  }
}

onMounted(refresh)

async function adjust(kind: 'too_hard' | 'too_easy', dimension: 'listening' | 'speaking') {
  busy.value = true
  failure.value = ''
  try {
    await api.patch('/api/settings', { manual: kind, dimension })
    await refresh()
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <SubPage title="难度">
    <div class="card">
      <div class="levels">
        <p class="stat">
          <small>听力档</small>
          <strong>{{ level ? levelLabel(level) : '-' }}</strong>
          <span>音频语速与句长</span>
          <template v-if="level && LEVEL_DESCRIPTIONS[level]">
            <span>英语水平：{{ LEVEL_DESCRIPTIONS[level].ability }}</span>
            <span>期望目标：{{ LEVEL_DESCRIPTIONS[level].goal }}</span>
          </template>
        </p>
        <p class="stat">
          <small>表达档</small>
          <strong>{{ speakingLevel ? levelLabel(speakingLevel) : '-' }}</strong>
          <span>回答的用词与句式</span>
          <template v-if="speakingLevel && LEVEL_DESCRIPTIONS[speakingLevel]">
            <span>英语水平：{{ LEVEL_DESCRIPTIONS[speakingLevel].ability }}</span>
            <span>期望目标：{{ LEVEL_DESCRIPTIONS[speakingLevel].goal }}</span>
          </template>
        </p>
      </div>
      <p class="note">表达档按重说是否采纳自动调整，也可手动微调；表达档不会超过听力档。</p>
      <button
        class="ghost"
        type="button"
        :disabled="busy"
        @click="router.push('/onboard?mode=recalibrate')"
      >
        重新校准起点
      </button>
      <p class="note">重听三档试听；听力档按新选择重置，表达档回到听力档减一，历史记录保留。</p>
      <div class="row">
        <button class="ghost" type="button" :disabled="busy" @click="adjust('too_hard', 'listening')">
          听力太难
        </button>
        <button class="ghost" type="button" :disabled="busy" @click="adjust('too_easy', 'listening')">
          听力太简单
        </button>
      </div>
      <div class="row">
        <button class="ghost" type="button" :disabled="busy" @click="adjust('too_hard', 'speaking')">
          表达太难
        </button>
        <button class="ghost" type="button" :disabled="busy" @click="adjust('too_easy', 'speaking')">
          表达太简单
        </button>
      </div>
    </div>
    <section class="history">
      <h2>变更历史</h2>
      <p v-if="history.length === 0" class="empty">还没有调整过档位。</p>
      <ul v-else>
        <li v-for="(event, index) in history" :key="index">
          <span class="moved">{{ movedLabel(event) }}</span>
          <small>{{ reasonLabel(event) }}</small>
        </li>
      </ul>
    </section>
    <p v-if="failure" class="failure">{{ failure }}</p>
  </SubPage>
</template>

<style scoped>
.card {
  display: grid;
  gap: var(--space-3);
  padding: var(--space-4);
  border-radius: var(--radius-lg);
  background: var(--c-surface);
}

.levels {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-3);
}

.stat {
  display: grid;
  gap: 2px;
  margin: 0;
  padding: var(--space-3);
  border-radius: var(--radius);
  background: var(--c-bg);
}

.stat small,
.stat span {
  color: var(--c-muted);
  font-size: 12px;
}

.stat strong {
  color: var(--c-text);
  font-size: 24px;
  font-weight: 600;
  line-height: 1.2;
}

.note {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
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

.history {
  display: grid;
  gap: var(--space-2);
}

.history h2 {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
  font-weight: 500;
}

.history ul {
  display: grid;
  gap: var(--space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.history li {
  display: grid;
  gap: 2px;
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius);
  background: var(--c-surface);
}

.moved {
  font-size: var(--font-body);
}

.history li small {
  color: var(--c-muted);
  font-size: var(--font-small);
}

.empty {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}

.failure {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}
</style>