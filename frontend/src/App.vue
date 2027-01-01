<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { useRoute } from 'vue-router'

// The drill, review and conversation pages own the bottom of the screen: their record button sits
// exactly where the tabs would be, so the bar steps aside there.
const route = useRoute()
const showTabs = () =>
  !route.path.startsWith('/drill') &&
  !route.path.startsWith('/review') &&
  !route.path.startsWith('/chat')

// The conversation page owns the whole viewport: with the shell free to grow, its header and mic
// button ended up outside the screen and the middle scrolled instead.
const immersive = () => route.path.startsWith('/chat')

// A phone browser that draws its own toolbar over the page hides whatever is pinned to the
// layout viewport's bottom. `?debug=1` prints what the browser actually reports so the gap can
// be measured on the device instead of guessed.
const showDebug = new URLSearchParams(location.search).has('debug')
const metrics = ref('')
const bar = ref<HTMLElement>()

function measure() {
  const vv = window.visualViewport
  const rect = bar.value?.getBoundingClientRect()
  const bottom = bar.value ? getComputedStyle(bar.value).bottom : 'n/a'
  metrics.value = [
    `inner ${window.innerWidth}x${window.innerHeight}`,
    `vv ${vv ? `${Math.round(vv.width)}x${Math.round(vv.height)} top=${Math.round(vv.offsetTop)}` : 'none'}`,
    `doc ${document.documentElement.clientHeight}`,
    `bar ${rect ? `${Math.round(rect.top)}..${Math.round(rect.bottom)}` : 'absent'} bottom:${bottom}`,
  ].join('\n')
}

let frame = 0
function schedule() {
  cancelAnimationFrame(frame)
  frame = requestAnimationFrame(measure)
}

onMounted(() => {
  if (!showDebug) return
  measure()
  window.addEventListener('resize', schedule)
  window.visualViewport?.addEventListener('resize', schedule)
  window.visualViewport?.addEventListener('scroll', schedule)
})

onUnmounted(() => {
  cancelAnimationFrame(frame)
  window.removeEventListener('resize', schedule)
  window.visualViewport?.removeEventListener('resize', schedule)
  window.visualViewport?.removeEventListener('scroll', schedule)
})
</script>

<template>
  <main class="shell" :class="{ immersive: immersive() }">
    <RouterView />
    <nav v-if="showTabs()" ref="bar" class="bar">
      <RouterLink to="/">今日</RouterLink>
      <RouterLink to="/library">语料</RouterLink>
      <RouterLink to="/settings">设置</RouterLink>
    </nav>
    <pre v-if="showDebug" class="debug">{{ metrics }}</pre>
  </main>
</template>

<style scoped>
.shell {
  display: flex;
  flex-direction: column;
  max-width: 560px;
  margin: 0 auto;
  min-height: 100vh;
  min-height: 100dvh;
  padding: calc(var(--space-4) + var(--safe-top)) var(--space-4) var(--space-4);
}

.shell.immersive {
  height: 100dvh;
  min-height: 0;
  overflow: hidden;
  padding-bottom: 0;
}

/* The bar stays in the document flow and sticks to the bottom, so a browser that paints its own
   toolbar over the page cannot drop it the way a fixed layer gets dropped. */
.bar {
  position: sticky;
  bottom: 0;
  flex: none;
  display: flex;
  margin: auto calc(var(--space-4) * -1) calc(var(--space-4) * -1);
  padding-bottom: var(--safe-bottom);
  border-top: 1px solid var(--c-border);
  background: var(--c-surface);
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

.debug {
  position: fixed;
  z-index: 10;
  top: var(--space-2);
  right: var(--space-2);
  left: var(--space-2);
  margin: 0;
  padding: var(--space-2);
  border-radius: var(--radius);
  background: rgb(0 0 0 / 72%);
  color: #fff;
  font-size: 12px;
  line-height: 1.4;
  white-space: pre-wrap;
  pointer-events: none;
}
</style>
