<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'

import AudioButton from '../components/AudioButton.vue'
import { api } from '../lib/api'

// One question, three full versions: speed, sentence shape and word difficulty move together.
const rows = [
  { level: 1, rate: 0.75, sentence: 'What did you do yesterday?', note: '慢速 · 短句 · 常用词' },
  {
    level: 2,
    rate: 0.9,
    sentence: 'What did you work on yesterday, and is anything blocking you?',
    note: '中速 · 句子稍长',
  },
  {
    level: 3,
    rate: 1,
    sentence: "Could you walk me through what you got done yesterday and whether anything's blocking you?",
    note: '常速 · 复合句 · 带短语动词',
  },
]

const router = useRouter()
const busy = ref(false)
const failure = ref('')

function audioUrl(rate: number, sentence: string): string {
  return `/api/tts?rate=${rate}&text=${encodeURIComponent(sentence)}`
}

async function choose(level: number, skipped = false) {
  busy.value = true
  failure.value = ''
  try {
    await api.post('/api/onboard', { level, skipped })
    router.replace('/')
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="onboard">
    <header class="head">
      <h1>先挑一个听得懂的版本</h1>
      <p class="hint">
        三句话意思一样，只是快慢、句长和用词不同。选一句听着不费力的，之后会随你的表现自动调整。
      </p>
    </header>

    <article v-for="row in rows" :key="row.level" class="card">
      <div class="row">
        <AudioButton :src="audioUrl(row.rate, row.sentence)" round label="试听" />
        <p class="note">{{ row.note }}</p>
      </div>
      <button class="pick" type="button" :disabled="busy" @click="choose(row.level)">
        这句能听懂
      </button>
    </article>

    <button class="skip" type="button" :disabled="busy" @click="choose(1, true)">
      跳过，从最慢的开始
    </button>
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
