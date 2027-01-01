<script setup lang="ts">
import { useRouter } from 'vue-router'

const props = defineProps<{ title: string; to?: string }>()
const router = useRouter()

// A finished task has nothing to go back to inside the flow, so the caller names the page instead.
function goBack() {
  if (props.to) void router.replace(props.to)
  else router.back()
}
</script>

<template>
  <section class="subpage">
    <header class="head">
      <button class="back" type="button" aria-label="返回" @click="goBack">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7" /></svg>
      </button>
      <h1>{{ title }}</h1>
    </header>
    <slot />
  </section>
</template>

<style scoped>
.subpage {
  display: grid;
  gap: var(--space-3);
  align-content: start;
}

.head {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.head h1 {
  margin: 0;
  font-size: var(--font-title);
}

.back {
  display: grid;
  width: var(--tap);
  height: var(--tap);
  place-items: center;
  border: 0;
  border-radius: 999px;
  background: transparent;
  color: var(--c-text);
  cursor: pointer;
}

.back svg {
  width: 22px;
  height: 22px;
  fill: none;
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
  stroke-linejoin: round;
}
</style>