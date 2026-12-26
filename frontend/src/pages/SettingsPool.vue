<script setup lang="ts">
import { onMounted, ref } from 'vue'

import ScenarioPool, { type ScenarioCard } from '../components/ScenarioPool.vue'
import SubPage from '../components/SubPage.vue'
import { api } from '../lib/api'

const scenarios = ref<ScenarioCard[]>([])
const pool = ref<string[]>([])
const poolSaved = ref(false)
const busy = ref(false)
const failure = ref('')

async function refresh() {
  try {
    const data = await api.get<{ scenarioPool: string[]; scenarios: ScenarioCard[] }>('/api/settings')
    scenarios.value = data.scenarios
    pool.value = data.scenarioPool
  } catch (err) {
    failure.value = (err as Error).message
  }
}

onMounted(refresh)

async function savePool() {
  busy.value = true
  failure.value = ''
  poolSaved.value = false
  try {
    await api.patch('/api/settings/pool', { scenarioPool: pool.value })
    await refresh()
    poolSaved.value = true
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <SubPage title="场景池">
    <ScenarioPool v-model="pool" :scenarios="scenarios" />
    <button class="ghost" type="button" :disabled="busy" @click="savePool">
      {{ poolSaved ? '已保存' : '保存场景池' }}
    </button>
    <p v-if="failure" class="failure">{{ failure }}</p>
  </SubPage>
</template>

<style scoped>
.ghost {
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

.failure {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}
</style>