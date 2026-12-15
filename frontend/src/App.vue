<script setup lang="ts">
import { useRoute } from 'vue-router'

// The drill page owns the bottom of the screen: its record button sits exactly where the tabs
// would be, so the bar steps aside there.
const route = useRoute()
const showTabs = () => !route.path.startsWith('/drill')
</script>

<template>
  <main class="shell" :class="{ tabs: showTabs() }">
    <RouterView />
    <nav v-if="showTabs()" class="bar">
      <RouterLink to="/">今日</RouterLink>
      <RouterLink to="/library">语料</RouterLink>
      <RouterLink to="/settings">设置</RouterLink>
    </nav>
  </main>
</template>

<style scoped>
.shell {
  max-width: 560px;
  margin: 0 auto;
  min-height: 100dvh;
  padding: calc(var(--space-4) + var(--safe-top)) var(--space-4) var(--space-4);
}

.shell.tabs {
  padding-bottom: calc(76px + var(--safe-bottom));
}

.bar {
  position: fixed;
  right: 0;
  bottom: 0;
  left: 0;
  display: flex;
  max-width: 560px;
  margin: 0 auto;
  padding-bottom: var(--safe-bottom);
  background: var(--c-surface);
  border-top: 1px solid var(--c-border);
}

.bar a {
  flex: 1;
  display: grid;
  min-height: var(--tap);
  place-items: center;
  color: var(--c-muted);
  font-size: var(--font-small);
  text-decoration: none;
}

.bar a.router-link-active {
  color: var(--c-primary);
}
</style>
