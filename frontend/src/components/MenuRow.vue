<script setup lang="ts">
defineProps<{ to: string; title: string; summary?: string }>()
</script>

<template>
  <RouterLink :to="to" class="menu-row">
    <span class="title">{{ title }}</span>
    <span v-if="summary" class="summary">{{ summary }}</span>
    <svg class="chev" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7" /></svg>
  </RouterLink>
</template>

<style scoped>
.menu-row {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  min-height: var(--tap);
  padding: var(--space-4);
  border-radius: var(--radius-lg);
  background: var(--c-surface);
  color: var(--c-text);
  text-decoration: none;
}

.title {
  flex: 1;
  font-size: var(--font-body);
}

.summary {
  color: var(--c-muted);
  font-size: var(--font-small);
}

.chev {
  width: 18px;
  height: 18px;
  flex: 0 0 auto;
  fill: none;
  stroke: var(--c-muted);
  stroke-width: 2;
  stroke-linecap: round;
  stroke-linejoin: round;
}
</style>