<script setup lang="ts">
import { ref } from 'vue'

// Temporary microphone probe: confirms the HTTPS dev server grants getUserMedia on a phone.
const status = ref('not requested')

async function askMic() {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    stream.getTracks().forEach((track) => track.stop())
    status.value = 'microphone granted'
  } catch (err) {
    status.value = `microphone failed: ${(err as Error).message}`
  }
}
</script>

<template>
  <main class="shell">
    <h1>Echo Speak</h1>
    <p class="hint">Frontend scaffold. Views and routing land with the drill loop.</p>
    <button class="probe" type="button" @click="askMic">Test microphone</button>
    <p class="hint">{{ status }}</p>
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

.probe {
  min-height: var(--tap);
  margin: var(--space-4) 0 var(--space-2);
  padding: 0 var(--space-4);
  border: 1px solid var(--c-border);
  border-radius: var(--radius);
  background: var(--c-surface);
  font: inherit;
}
</style>