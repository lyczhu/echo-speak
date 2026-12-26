<script setup lang="ts">
import { onMounted, ref } from 'vue'

import SubPage from '../components/SubPage.vue'
import { api } from '../lib/api'

const spokenTodayMs = ref(0)
const activeDays = ref(0)
const failure = ref('')

onMounted(async () => {
  try {
    const data = await api.get<{ spokenTodayMs: number; activeDaysLastWeek: number }>('/api/settings')
    spokenTodayMs.value = data.spokenTodayMs
    activeDays.value = data.activeDaysLastWeek
  } catch (err) {
    failure.value = (err as Error).message
  }
})
</script>

<template>
  <SubPage title="开口量">
    <div class="figures">
      <p>
        <small>今天开口</small>
        <strong>{{ Math.round(spokenTodayMs / 1000) }} 秒</strong>
      </p>
      <p>
        <small>最近一周</small>
        <strong>{{ activeDays }} 天</strong>
      </p>
    </div>
    <p v-if="failure" class="failure">{{ failure }}</p>
  </SubPage>
</template>

<style scoped>
.figures {
  display: flex;
  gap: var(--space-6);
  padding: var(--space-4);
  border-radius: var(--radius-lg);
  background: var(--c-surface);
}

.figures p {
  display: grid;
  gap: 2px;
  margin: 0;
}

.figures strong {
  font-size: 24px;
  font-weight: 600;
  line-height: 1.2;
}

.figures small {
  color: var(--c-muted);
  font-size: var(--font-small);
}

.failure {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}
</style>