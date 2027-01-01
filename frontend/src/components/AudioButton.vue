<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'

const props = withDefaults(
  defineProps<{
    src: string
    label?: string
    round?: boolean
    primary?: boolean
    preload?: 'auto' | 'none'
    icon?: 'play' | 'speaker'
  }>(),
  { label: '播放', round: false, primary: false, preload: 'auto', icon: 'play' },
)

// Fires on the first play of each clip: the listening turn uses it to let the record button take
// over as the primary action once something has actually been heard.
const emit = defineEmits<{ started: [] }>()

const audio = ref<HTMLAudioElement>()
const playing = ref(false)
const loading = ref(false)
const plays = ref(0)
const announced = ref(false)

const text = computed(() => {
  if (loading.value) return '加载中'
  if (playing.value) return '暂停'
  return plays.value > 0 ? '再听一遍' : props.label
})

// Only used when the visible text is gone: an icon-only button needs its own name.
const ariaLabel = computed(() => (props.round ? `${text.value}语音` : undefined))

async function toggle() {
  const el = audio.value
  if (!el) return
  if (playing.value) {
    el.pause()
    return
  }
  try {
    await el.play()
  } catch {
    // A rejected play (codec, aborted load) must not leave the button stuck on 暂停.
    playing.value = false
    loading.value = false
  }
}

function onPlaying() {
  playing.value = true
  loading.value = false
  if (!announced.value) {
    announced.value = true
    emit('started')
  }
}

function onStopped() {
  playing.value = false
  loading.value = false
}

function onEnded() {
  onStopped()
  plays.value += 1
}

// A new turn means a new clip; the count and the label belong to the clip that was played, and the
// previous one must stop instead of playing on under the new sentence.
watch(
  () => props.src,
  () => {
    audio.value?.pause()
    if (audio.value) audio.value.currentTime = 0
    plays.value = 0
    announced.value = false
    playing.value = false
    loading.value = false
  },
)

// Leaving the screen mid-clip must not keep playing into the next turn.
onUnmounted(() => audio.value?.pause())
</script>

<template>
  <span class="audio-wrap" :class="{ round, primary }">
    <!-- Hidden on purpose: the native player's 24px play triangle is the control this replaces. -->
    <audio
      ref="audio"
      :src="src"
      :preload="preload"
      @waiting="loading = true"
      @playing="onPlaying"
      @pause="onStopped"
      @ended="onEnded"
      @error="onStopped"
    />
    <button class="audio" type="button" :aria-label="ariaLabel" @click="toggle">
      <svg
        v-if="!playing && icon === 'speaker'"
        class="speaker"
        viewBox="0 0 24 24"
        aria-hidden="true"
      >
        <path d="M11 5L6 9H3v6h3l5 4z" />
        <path d="M15.5 9.2a4 4 0 0 1 0 5.6" />
        <path d="M18 6.8a7.5 7.5 0 0 1 0 10.4" />
      </svg>
      <svg v-else-if="!playing" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5l11 7-11 7z" /></svg>
      <svg v-else viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5h3v14H8zM13 5h3v14h-3z" /></svg>
      <span v-if="!round" class="text">{{ text }}</span>
    </button>
  </span>
</template>

<style scoped>
.audio-wrap {
  display: block;
}

.audio-wrap audio {
  display: none;
}

.audio {
  display: flex;
  width: 100%;
  min-height: var(--tap-primary);
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  padding: 0 var(--space-4);
  border: 1px solid var(--c-border);
  border-radius: 999px;
  background: var(--c-surface);
  color: var(--c-text);
  font-family: inherit;
  font-size: var(--font-body);
  white-space: nowrap;
}

.round .audio {
  width: var(--tap-primary);
  padding: 0;
}

.primary .audio {
  border-color: transparent;
  background: var(--c-primary);
  color: #fff;
}

.audio:active {
  background: var(--c-bg);
}

.primary .audio:active {
  background: var(--c-primary);
  filter: brightness(0.92);
}

svg {
  width: 22px;
  height: 22px;
  fill: currentColor;
}

svg.speaker {
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}
</style>
