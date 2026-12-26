<script setup lang="ts">
import { onMounted, ref } from 'vue'

import SubPage from '../components/SubPage.vue'
import WeakList from '../components/WeakList.vue'
import { api } from '../lib/api'
import { describeWeak, type WeakEntry } from '../lib/weak'

const weak = ref<WeakEntry[]>([])
const failure = ref('')

onMounted(async () => {
  try {
    const data = await api.get<{
      weak: { kind: string; key: string; evidenceCount: number; text?: string | null }[]
    }>('/api/library')
    weak.value = data.weak.map((item) => ({
      key: item.key,
      kind: item.kind,
      ...describeWeak(item.kind, item.key, item.evidenceCount, item.text),
    }))
  } catch (err) {
    failure.value = (err as Error).message
  }
})
</script>

<template>
  <SubPage title="薄弱点">
    <WeakList :items="weak" />
    <p v-if="failure" class="failure">{{ failure }}</p>
  </SubPage>
</template>

<style scoped>
.failure {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}
</style>