<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AudioButton from '../components/AudioButton.vue'
import ScenarioPool, { type ScenarioCard } from '../components/ScenarioPool.vue'
import { api } from '../lib/api'
import { LEVEL_DESCRIPTIONS } from '../lib/level'

// One question, three full versions: speed, sentence shape and word difficulty move together.
const rows = [
  { level: 1, rate: 0.75, sentence: 'What did you do yesterday?' },
  {
    level: 2,
    rate: 0.9,
    sentence: 'What did you work on yesterday, and is anything blocking you?',
  },
  {
    level: 3,
    rate: 1,
    sentence: "Could you walk me through what you got done yesterday and whether anything's blocking you?",
  },
]

const router = useRouter()
const route = useRoute()
// Recalibration re-runs the listening pick and resets both axes; the scene pool stays as it was.
const recalibrate = route.query.mode === 'recalibrate'
const busy = ref(false)
const failure = ref('')
// Two steps: pick the level by ear, then pick the scenes worth practising.
const step = ref<'level' | 'pool'>('level')
const pendingLevel = ref(1)
const scenarios = ref<ScenarioCard[]>([])
const pool = ref<string[]>([])

onMounted(async () => {
  const data = await api
    .get<{ scenarios: ScenarioCard[] }>('/api/settings')
    .catch(() => null)
  scenarios.value = data?.scenarios ?? []
})

function audioUrl(rate: number, sentence: string): string {
  return `/api/tts?rate=${rate}&text=${encodeURIComponent(sentence)}`
}

async function submit(level: number, skipped: boolean, scenePool?: string[]) {
  busy.value = true
  failure.value = ''
  try {
    await api.post('/api/onboard', { level, skipped, pool: scenePool, recalibrate })
    router.replace('/')
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    busy.value = false
  }
}

function choose(level: number, skipped = false) {
  if (skipped || recalibrate || scenarios.value.length === 0) {
    void submit(level, skipped)
    return
  }
  pendingLevel.value = level
  pool.value = scenarios.value.map((row) => row.slug)
  step.value = 'pool'
}

function confirmPool() {
  void submit(pendingLevel.value, false, pool.value)
}
</script>

<template>
  <section class="onboard">
    <template v-if="step === 'level'">
      <header class="head">
        <h1>{{ recalibrate ? '重新校准起点' : '先挑一个听得懂的版本' }}</h1>
        <p class="hint">
          {{
            recalibrate
              ? '重听三个版本，选一句听着不费力的；听力档按新选择重置，表达档回到听力档减一。'
              : '三句话意思一样，只是快慢、句长和用词不同。选一句听着不费力的，之后会随你的表现自动调整。'
          }}
        </p>
      </header>

      <article v-for="row in rows" :key="row.level" class="card">
        <div class="row">
          <AudioButton :src="audioUrl(row.rate, row.sentence)" round label="试听" />
          <div class="self">
            <p class="note">英语水平：{{ LEVEL_DESCRIPTIONS[row.level].ability }}</p>
            <p class="note">期望目标：{{ LEVEL_DESCRIPTIONS[row.level].goal }}</p>
          </div>
        </div>
        <button class="pick" type="button" :disabled="busy" @click="choose(row.level)">
          这句能听懂
        </button>
      </article>

      <button class="skip" type="button" :disabled="busy" @click="choose(1, true)">
        跳过，从最慢的开始
      </button>
    </template>

    <template v-else>
      <header class="head">
        <h1>想练哪些场景？</h1>
        <p class="hint">勾选你用得上的；之后「开始练习」只在这个池子里安排，随时可在设置里改。</p>
      </header>

      <ScenarioPool v-model="pool" :scenarios="scenarios" />

      <button class="pick" type="button" :disabled="busy" @click="confirmPool">
        {{ pool.length > 0 ? `就练这 ${pool.length} 个场景` : '全部场景都练' }}
      </button>
      <button class="skip" type="button" :disabled="busy" @click="step = 'level'">
        返回重选档位
      </button>
    </template>

    <p v-if="failure" class="failure">{{ failure }}</p>
  </section>
</template>

<style scoped>
.onboard {
  display: grid;
  gap: var(--space-3);
}

h1 {
  margin: 0;
  font-size: var(--font-title);
}

.hint,
.note {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}

.hint {
  margin-top: var(--space-1);
}

.card {
  display: grid;
  gap: var(--space-3);
  padding: var(--space-3);
  border-radius: var(--radius-lg);
  background: var(--c-surface);
}

.row {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.note {
  flex: 1;
  font-size: var(--font-body);
}

.self {
  display: grid;
  flex: 1;
  gap: 2px;
}

.self .note {
  font-size: var(--font-small);
}

.pick,
.skip {
  min-height: var(--tap-primary);
  border-radius: 999px;
  font-family: inherit;
  font-size: var(--font-body);
}

.pick {
  border: 0;
  background: var(--c-primary);
  color: #fff;
}

.skip {
  min-height: var(--tap);
  border: 0;
  background: transparent;
  color: var(--c-muted);
}

.pick:disabled,
.skip:disabled {
  opacity: 0.5;
}

.failure {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}
</style>
