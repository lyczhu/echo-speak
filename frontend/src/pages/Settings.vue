<script setup lang="ts">
import { onMounted, ref } from 'vue'

import MenuRow from '../components/MenuRow.vue'
import { api } from '../lib/api'
import { levelLabel } from '../lib/level'

const spokenTodayMs = ref(0)
const activeDays = ref(0)
const level = ref<number>()
const speakingLevel = ref<number>()
const poolCount = ref(0)
const loaded = ref(false)
const failure = ref('')

onMounted(async () => {
  try {
    const data = await api.get<{
      spokenTodayMs: number
      activeDaysLastWeek: number
      level: number
      speakingLevel: number
      scenarioPool: string[]
    }>('/api/settings')
    spokenTodayMs.value = data.spokenTodayMs
    activeDays.value = data.activeDaysLastWeek
    level.value = data.level
    speakingLevel.value = data.speakingLevel
    poolCount.value = data.scenarioPool.length
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    loaded.value = true
  }
})
</script>

<template>
  <section class="settings">
    <h1>设置</h1>
    <div class="menu">
      <MenuRow
        to="/settings/stats"
        title="开口量"
        :summary="loaded ? `今天 ${Math.round(spokenTodayMs / 1000)} 秒 · 一周 ${activeDays} 天` : ''"
      />
      <MenuRow
        to="/settings/level"
        title="难度"
        :summary="loaded && level && speakingLevel ? `听力 ${levelLabel(level)} · 表达 ${levelLabel(speakingLevel)}` : ''"
      />
      <MenuRow to="/settings/pool" title="场景池" :summary="loaded ? `${poolCount} 已选` : ''" />
    </div>
    <p v-if="failure" class="failure">{{ failure }}</p>
  </section>
</template>

<style scoped>
.settings {
  display: grid;
  gap: var(--space-3);
  align-content: start;
}

h1 {
  margin: 0;
  font-size: var(--font-title);
}

.menu {
  display: grid;
  gap: var(--space-2);
}

.failure {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}
</style>