<template>
  <main class="shell">
    <h1>Echo Speak</h1>
    <p class="hint">Frontend scaffold. Views and routing land with the drill loop.</p>
  </main>
</template>

<style scoped>
.shell {
  max-width: 560px;
  margin: 0 auto;
  min-height: 100dvh;
  padding: calc(var(--space-4) + var(--safe-top)) var(--space-4)
    calc(var(--space-4) + var(--safe-bottom));
}

h1 {
  margin: 0 0 var(--space-2);
  font-size: var(--font-title);
}

.hint {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}
</style>