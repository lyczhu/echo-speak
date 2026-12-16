<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  item: { type: string; severity: string; sayableVersion: string; reasonZh: string }
}>()

const LABELS: Record<string, string> = {
  blocking: '要改',
  noticeable: '可以更好',
  polish: '润色',
}

const label = computed(() => LABELS[props.item.severity] ?? props.item.severity)
</script>

<template>
  <article class="card" :class="item.severity">
    <p class="say">{{ item.sayableVersion }}</p>
    <p class="why">
      <span class="label">{{ label }}</span>
      {{ item.reasonZh }}
    </p>
  </article>
</template>

<style scoped>
.card {
  padding: var(--space-4);
  border-left: 3px solid var(--c-primary);
  border-radius: var(--radius-lg);
  background: var(--c-surface);
}

.card.blocking {
  border-left-color: var(--c-danger);
}

.card.polish {
  border-left-color: var(--c-muted);
}

.say {
  margin: 0 0 var(--space-1);
  font-size: var(--font-title);
  line-height: 1.4;
}

.why {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}

.label {
  display: inline-block;
  margin-right: var(--space-1);
  padding: 0 var(--space-1);
  border-radius: 4px;
  background: var(--c-bg);
  color: var(--c-text);
}
</style>
