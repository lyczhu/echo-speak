<script setup lang="ts">
import { onMounted, ref } from 'vue'

import AudioButton from '../components/AudioButton.vue'
import { api } from '../lib/api'
import { describeWeak } from '../lib/weak'

type Chunk = { textEn: string; intentZh: string }
type WeakView = {
  key: string
  word: string
  phone: string
  count: number
  speakable: boolean
}

const due = ref<Chunk[]>([])
const weak = ref<WeakView[]>([])
const loaded = ref(false)
const failure = ref('')
// The full corpus is paged: only the first page loads with the screen.
const settled = ref<(Chunk & { scenarioSlug?: string | null })[]>([])
const settledTotal = ref(0)
const loadingMore = ref(false)
const PAGE_SIZE = 20

// Reviewing is listening first: the chunk is played at a slightly slower rate than the drill.
function chunkAudio(text: string): string {
  return `/api/tts?rate=0.9&text=${encodeURIComponent(text)}`
}

function wordAudio(word: string): string {
  return `/api/tts?rate=0.75&text=${encodeURIComponent(word)}`
}

onMounted(async () => {
  try {
    const data = await api.get<{
      due: Chunk[]
      weak: { kind: string; key: string; evidenceCount: number; text?: string | null }[]
    }>('/api/library')
    due.value = data.due
    weak.value = data.weak.map((item) => ({
      key: item.key,
      ...describeWeak(item.kind, item.key, item.evidenceCount, item.text),
    }))
    const page = await api.get<{ items: (Chunk & { scenarioSlug?: string | null })[]; total: number }>(
      `/api/library/chunks?limit=${PAGE_SIZE}&offset=0`,
    )
    settled.value = page.items
    settledTotal.value = page.total
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    loaded.value = true
  }
})

async function loadMore() {
  loadingMore.value = true
  failure.value = ''
  try {
    const page = await api.get<{ items: (Chunk & { scenarioSlug?: string | null })[]; total: number }>(
      `/api/library/chunks?limit=${PAGE_SIZE}&offset=${settled.value.length}`,
    )
    settled.value = [...settled.value, ...page.items]
    settledTotal.value = page.total
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    loadingMore.value = false
  }
}
</script>

<template>
  <section class="library">
    <div class="row">
      <h1>待复习</h1>
      <RouterLink v-if="due.length" class="go" to="/review">开始复习</RouterLink>
    </div>
    <p v-if="loaded && due.length === 0" class="empty">还没有待复习的语块，重说通过的句子会进这里。</p>
    <ul v-else>
      <li v-for="chunk in due" :key="chunk.textEn">
        <div class="body">
          <span class="say">{{ chunk.textEn }}</span>
          <small>{{ chunk.intentZh }}</small>
        </div>
        <AudioButton :src="chunkAudio(chunk.textEn)" round preload="none" />
      </li>
    </ul>

    <h1>薄弱点</h1>
    <p v-if="loaded && weak.length === 0" class="empty">还没有累计的薄弱点。</p>
    <ul v-else>
      <li v-for="item in weak" :key="item.key">
        <div class="body">
          <span class="say">{{ item.word }}</span>
          <small>{{ item.phone }} · 累计 {{ item.count }} 次</small>
        </div>
        <AudioButton v-if="item.speakable" :src="wordAudio(item.word)" round preload="none" />
      </li>
    </ul>

    <div class="row">
      <h1>已沉淀</h1>
      <span v-if="settledTotal" class="count">共 {{ settledTotal }} 句</span>
    </div>
    <p v-if="loaded && settledTotal === 0" class="empty">
      还没有沉淀的语块，重说通过的句子会进这里。
    </p>
    <ul v-else>
      <li v-for="chunk in settled" :key="chunk.textEn">
        <div class="body">
          <span class="say">{{ chunk.textEn }}</span>
          <small>{{ chunk.intentZh }}</small>
        </div>
        <AudioButton :src="chunkAudio(chunk.textEn)" round preload="none" />
      </li>
    </ul>
    <button
      v-if="settled.length < settledTotal"
      class="more"
      type="button"
      :disabled="loadingMore"
      @click="loadMore"
    >
      {{ loadingMore ? '加载中…' : `加载更多（还有 ${settledTotal - settled.length} 句）` }}
    </button>

    <p v-if="failure" class="failure">{{ failure }}</p>
  </section>
</template>

<style scoped>
.library {
  display: grid;
  gap: var(--space-2);
}

h1 {
  margin: var(--space-2) 0 0;
  font-size: var(--font-title);
}

.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: var(--space-2);
}

.row h1 {
  margin: 0;
}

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

ul {
  display: grid;
  gap: var(--space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

li {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-3);
  border-radius: var(--radius-lg);
  background: var(--c-surface);
}

.body {
  display: grid;
  flex: 1;
  gap: 2px;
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
  padding: var(--space-4);
  border-radius: var(--radius-lg);
  background: var(--c-surface);
}

.failure {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}

.count {
  color: var(--c-muted);
  font-size: var(--font-small);
}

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
</style>
