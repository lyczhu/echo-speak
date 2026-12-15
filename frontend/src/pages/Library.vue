<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { api } from '../lib/api'

type Chunk = { textEn: string; intentZh: string }
type Weak = { key: string; evidenceCount: number }

const due = ref<Chunk[]>([])
const weak = ref<Weak[]>([])
const loaded = ref(false)
const failure = ref('')

onMounted(async () => {
  try {
    const data = await api.get<{ due: Chunk[]; weak: Weak[] }>('/api/library')
    due.value = data.due
    weak.value = data.weak
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    loaded.value = true
  }
})
</script>

<template>
  <section class="library">
    <h1>待复习</h1>
    <p v-if="loaded && due.length === 0" class="empty">还没有待复习的语块，重说通过的句子会进这里。</p>
    <ul v-else>
      <li v-for="chunk in due" :key="chunk.textEn">
        <span class="say">{{ chunk.textEn }}</span>
        <small>{{ chunk.intentZh }}</small>
      </li>
    </ul>

    <h1>薄弱点</h1>
    <p v-if="loaded && weak.length === 0" class="empty">还没有累计的薄弱点。</p>
    <ul v-else>
      <li v-for="item in weak" :key="item.key">
        <span class="say">{{ item.key }}</span>
        <small>× {{ item.evidenceCount }}</small>
      </li>
    </ul>

    <p v-if="failure" class="failure">{{ failure }}</p>
  </section>
</template>

<style scoped>
.library {
  display: grid;
  gap: var(--space-3);
}

h1 {
  margin: var(--space-2) 0 0;
  font-size: var(--font-title);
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

.say {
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
