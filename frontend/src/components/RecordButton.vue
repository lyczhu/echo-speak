<script setup lang="ts">
import { onUnmounted, ref } from 'vue'

import { createRecorder } from '../lib/recorder'

const props = defineProps<{ disabled?: boolean; quiet?: boolean }>()
const emit = defineEmits<{ recorded: [{ blob: Blob; ext: string; ms: number }] }>()

const recorder = createRecorder()
const recording = ref(false)
const seconds = ref(0)
const failure = ref('')
let timer: number | undefined

function reset() {
  window.clearInterval(timer)
  recording.value = false
  seconds.value = 0
}

async function toggle() {
  if (props.disabled) return
  failure.value = ''
  try {
    if (!recording.value) {
      await recorder.start()
      recording.value = true
      timer = window.setInterval(() => {
        seconds.value = Math.floor(recorder.elapsedMs() / 1000)
      }, 250)
      return
    }
    const { blob, ext } = await recorder.stop()
    const ms = recorder.elapsedMs()
    reset()
    emit('recorded', { blob, ext, ms })
  } catch (err) {
    // A refused microphone permission lands here, and the button has to look tappable again.
    reset()
    failure.value = (err as Error).message
  }
}

// Leaving the page mid-recording must not keep the microphone or the wake lock held.
onUnmounted(() => {
  window.clearInterval(timer)
  if (recording.value) void recorder.stop().catch(() => undefined)
})
</script>

<template>
  <div class="recorder">
    <button
      class="record"
      :class="{ live: recording, quiet: props.quiet && !recording }"
      :disabled="disabled"
      type="button"
      @click="toggle"
    >
      {{ recording ? `录音中 · ${seconds}s` : '点击开始说话' }}
    </button>
    <p v-if="failure" class="failure">{{ failure }}</p>
  </div>
</template>

<style scoped>
.recorder {
  width: 100%;
}

.record {
  width: 100%;
  min-height: var(--tap-primary);
  padding: 0 var(--space-4);
  border: 0;
  border-radius: 999px;
  background: var(--c-primary);
  color: #fff;
  font-family: inherit;
  font-size: var(--font-body);
}

.record.live {
  background: var(--c-danger);
}

.record.quiet {
  border: 1px solid var(--c-border);
  background: var(--c-surface);
  color: var(--c-text);
}

.record:disabled {
  opacity: 0.5;
}

.failure {
  margin: var(--space-2) 0 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}
</style>
