<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'

import { api } from '../lib/api'
import { startScene, type SceneCard, type SceneOptions } from '../lib/scene'

const props = defineProps<{ open: boolean }>()
const emit = defineEmits<{
  (e: 'close'): void
  (e: 'start', slug: string): void
}>()

const options = ref<SceneOptions | null>(null)
const showMore = ref(false)
const loading = ref(false)
const failure = ref('')
const panel = ref<HTMLElement | null>(null)
let fetched = false

const recommended = computed(() => startScene(options.value))

async function load() {
  if (fetched) return
  loading.value = true
  failure.value = ''
  try {
    options.value = await api.get<SceneOptions>('/api/chat/scenarios')
    fetched = true
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

watch(
  () => props.open,
  async (open) => {
    if (!open) return
    showMore.value = false
    void load()
    await nextTick()
    panel.value?.focus()
  },
)

function pick(row: SceneCard) {
  emit('start', row.slug)
}
</script>

<template>
  <div v-if="open" class="sheet" @click.self="emit('close')">
    <section
      ref="panel"
      class="panel"
      role="dialog"
      aria-modal="true"
      aria-label="选择场景"
      tabindex="-1"
      @keydown.esc="emit('close')"
    >
      <header class="head">
        <h2>选一个场景</h2>
        <button class="close" type="button" aria-label="关闭" @click="emit('close')">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
        </button>
      </header>

      <p v-if="failure" class="failure">{{ failure }}</p>

      <div class="body">
        <p v-if="loading" class="hint">正在准备场景…</p>
        <ul v-else class="scenes">
          <li v-for="row in options?.items ?? []" :key="row.slug">
            <button type="button" class="scene" @click="pick(row)">
              <span class="top">
                <span class="name">{{ row.titleZh }}</span>
                <span v-if="row.slug === recommended?.slug" class="badge">推荐</span>
              </span>
              <span class="role">{{ row.roleZh }}</span>
              <span class="reason">{{ row.reasonZh }}</span>
            </button>
          </li>
        </ul>

        <button
          v-if="options?.more.length"
          class="more"
          type="button"
          :aria-expanded="showMore"
          @click="showMore = !showMore"
        >
          更多场景（{{ options.more.length }}）
        </button>
        <ul v-if="showMore" class="scenes">
          <li v-for="row in options?.more ?? []" :key="row.slug">
            <button type="button" class="scene" @click="pick(row)">
              <span class="top">
                <span class="name">{{ row.titleZh }}</span>
              </span>
              <span class="role">{{ row.roleZh }}</span>
              <span class="reason">{{ row.reasonZh }}</span>
            </button>
          </li>
        </ul>
      </div>
    </section>
  </div>
</template>

<style scoped>
.sheet {
  position: fixed;
  inset: 0;
  z-index: 20;
  display: flex;
  flex-direction: column;
  justify-content: flex-end;
  background: rgb(22 24 29 / 40%);
}

.panel {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  max-height: 88dvh;
  overflow: hidden;
  padding: var(--space-4) var(--space-4) calc(var(--space-4) + var(--safe-bottom));
  border-radius: var(--radius-lg) var(--radius-lg) 0 0;
  background: var(--c-bg);
  outline: none;
}

/* The list scrolls on its own: sixteen cards must not push the header off the sheet. */
.body {
  display: flex;
  flex: 1;
  min-height: 0;
  flex-direction: column;
  gap: var(--space-3);
  overflow-y: auto;
  overscroll-behavior: contain;
}

.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.head h2 {
  margin: 0;
  font-size: var(--font-title);
}

.close {
  display: grid;
  width: var(--tap);
  height: var(--tap);
  place-items: center;
  border: 0;
  background: transparent;
  color: var(--c-muted);
}

.close svg {
  width: 22px;
  height: 22px;
  fill: none;
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
}

.scenes {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.scene {
  display: flex;
  flex-direction: column;
  gap: 2px;
  width: 100%;
  min-height: var(--tap);
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--c-border);
  border-radius: var(--radius);
  background: var(--c-surface);
  color: var(--c-text);
  font-family: inherit;
  text-align: left;
}

.scene:active {
  border-color: var(--c-primary);
  background: #eef3ff;
}

.top {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.name {
  font-size: 15px;
  font-weight: 600;
}

.badge {
  flex-shrink: 0;
  padding: 1px 8px;
  border-radius: 999px;
  background: #eef3ff;
  color: var(--c-primary);
  font-size: 11px;
}

.role,
.reason {
  overflow: hidden;
  color: var(--c-muted);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.more {
  align-self: start;
  min-height: var(--tap);
  border: 0;
  background: transparent;
  color: var(--c-primary);
  font-family: inherit;
  font-size: 14px;
}

.hint,
.failure {
  margin: 0;
  font-size: var(--font-small);
}

.failure {
  color: var(--c-danger);
}
</style>
