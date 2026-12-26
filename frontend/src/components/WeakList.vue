<script setup lang="ts">
import { computed } from 'vue'

import AudioButton from './AudioButton.vue'
import { groupWeak, type WeakEntry } from '../lib/weak'

const props = defineProps<{ items: WeakEntry[] }>()
const groups = computed(() => groupWeak(props.items))

function wordAudio(word: string): string {
  return `/api/tts?rate=0.75&text=${encodeURIComponent(word)}`
}
</script>

<template>
  <p v-if="groups.length === 0" class="empty">还没有累计的薄弱点。</p>
  <section v-for="group in groups" :key="group.title" class="group">
    <h2>{{ group.title }}</h2>
    <ul>
      <li v-for="item in group.items" :key="item.key">
        <div class="body">
          <span class="say">{{ item.word }}</span>
          <small>{{ item.phone }} · 累计 {{ item.count }} 次</small>
        </div>
        <AudioButton v-if="item.speakable" :src="wordAudio(item.word)" round preload="none" />
      </li>
    </ul>
  </section>
</template>

<style scoped>
.group {
  display: grid;
  gap: var(--space-2);
}

h2 {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
  font-weight: 500;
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

small {
  color: var(--c-muted);
  font-size: var(--font-small);
}

.empty {
  margin: 0;
  padding: var(--space-4);
  border-radius: var(--radius-lg);
  background: var(--c-surface);
  color: var(--c-muted);
  font-size: var(--font-small);
}
</style>