<script setup lang="ts">
import { onMounted, ref } from 'vue'

import ChunkList from '../components/ChunkList.vue'
import SubPage from '../components/SubPage.vue'
import { api } from '../lib/api'

type SettledChunk = { textEn: string; intentZh: string; scenarioSlug?: string | null }
const settled = ref<SettledChunk[]>([])
const total = ref(0)
const loadingMore = ref(false)
const failure = ref('')
const PAGE_SIZE = 20

function fetchPage(offset: number) {
  return api.get<{ items: SettledChunk[]; total: number }>(
    `/api/library/chunks?limit=${PAGE_SIZE}&offset=${offset}`,
  )
}

onMounted(async () => {
  try {
    const page = await fetchPage(0)
    settled.value = page.items
    total.value = page.total
  } catch (err) {
    failure.value = (err as Error).message
  }
})

async function loadMore() {
  loadingMore.value = true
  failure.value = ''
  try {
    const page = await fetchPage(settled.value.length)
    settled.value = [...settled.value, ...page.items]
    total.value = page.total
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    loadingMore.value = false
  }
}
</script>

<template>
  <SubPage :title="total ? `已沉淀 · ${total} 句` : '已沉淀'">
    <ChunkList :chunks="settled" empty="还没有沉淀的语块，重说通过的句子会进这里。" />
    <button
      v-if="settled.length < total"
      class="more"
      type="button"
      :disabled="loadingMore"
      @click="loadMore"
    >
      {{ loadingMore ? '加载中…' : `加载更多（还有 ${total - settled.length} 句）` }}
    </button>
    <p v-if="failure" class="failure">{{ failure }}</p>
  </SubPage>
</template>

<style scoped>
.more {
  min-height: var(--tap);
  border: 1px solid var(--c-border);
  border-radius: var(--radius);
  background: var(--c-surface);
  color: var(--c-text);
  font-family: inherit;
  font-size: var(--font-small);
}

.more:disabled {
  opacity: 0.5;
}

.failure {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}
</style>