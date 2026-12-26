<script setup lang="ts">
import { onMounted, ref } from 'vue'

import MenuRow from '../components/MenuRow.vue'
import { api } from '../lib/api'

const dueCount = ref(0)
const weakCount = ref(0)
const settledTotal = ref(0)
const loaded = ref(false)
const failure = ref('')

onMounted(async () => {
  try {
    const data = await api.get<{ due: unknown[]; weak: unknown[] }>('/api/library')
    dueCount.value = data.due.length
    weakCount.value = data.weak.length
    const page = await api.get<{ total: number }>('/api/library/chunks?limit=1&offset=0')
    settledTotal.value = page.total
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    loaded.value = true
  }
})
</script>

<template>
  <section class="library">
    <h1>语料</h1>
    <div class="menu">
      <MenuRow to="/library/due" title="待复习" :summary="loaded ? `${dueCount} 句` : ''" />
      <MenuRow to="/library/weak" title="薄弱点" :summary="loaded ? `${weakCount} 项` : ''" />
      <MenuRow to="/library/settled" title="已沉淀" :summary="loaded ? `共 ${settledTotal} 句` : ''" />
    </div>
    <p v-if="failure" class="failure">{{ failure }}</p>
  </section>
</template>

<style scoped>
.library {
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