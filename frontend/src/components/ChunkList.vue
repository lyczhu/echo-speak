<script setup lang="ts">
import AudioButton from './AudioButton.vue'

defineProps<{ chunks: { textEn: string; intentZh: string }[]; empty?: string }>()

// Reviewing is listening first: the chunk is played slightly slower than the drill.
function chunkAudio(text: string): string {
  return `/api/tts?rate=0.9&text=${encodeURIComponent(text)}`
}
</script>

<template>
  <p v-if="chunks.length === 0" class="empty">{{ empty ?? '还没有语块。' }}</p>
  <ul v-else>
    <li v-for="chunk in chunks" :key="chunk.textEn">
      <div class="body">
        <span class="say">{{ chunk.textEn }}</span>
        <small>{{ chunk.intentZh }}</small>
      </div>
      <AudioButton :src="chunkAudio(chunk.textEn)" round preload="none" />
    </li>
  </ul>
</template>

<style scoped>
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