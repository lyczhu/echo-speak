<script setup lang="ts">
import { onMounted, ref } from 'vue'

import ChunkList from '../components/ChunkList.vue'
import SubPage from '../components/SubPage.vue'
import { api } from '../lib/api'

const due = ref<{ textEn: string; intentZh: string }[]>([])
const failure = ref('')

onMounted(async () => {
  try {
    const data = await api.get<{ due: { textEn: string; intentZh: string }[] }>('/api/library')
    due.value = data.due
  } catch (err) {
    failure.value = (err as Error).message
  }
})
</script>

<template>
  <SubPage title="待复习">
    <RouterLink v-if="due.length" class="go" to="/review">开始复习</RouterLink>
    <ChunkList :chunks="due" empty="还没有待复习的语块，重说通过的句子会进这里。" />
    <p v-if="failure" class="failure">{{ failure }}</p>
  </SubPage>
</template>

<style scoped>
.go {
  display: grid;
  min-height: var(--tap);
  place-items: center;
  padding: 0 var(--space-4);
  border-radius: 999px;
  background: var(--c-primary);
  color: #fff;
  font-size: var(--font-small);
  text-decoration: none;
}

.failure {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}
</style>