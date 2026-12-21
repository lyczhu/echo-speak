<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import AudioButton from './AudioButton.vue'
import { api } from '../lib/api'
import {
  KIND_LABELS,
  reviewCards,
  spokenExpressions,
  turnMarker,
  type ReviewTurn,
} from '../lib/review'

const props = defineProps<{ sessionId: string }>()

const turns = ref<ReviewTurn[]>([])
const chunks = ref<{ textEn: string; intentZh: string }[]>([])
const scenario = ref<{ titleZh: string; titleEn: string } | null>(null)
const failure = ref('')
const expanded = ref<Set<string>>(new Set())

const cards = computed(() => reviewCards(turns.value))
const spoken = computed(() => spokenExpressions(turns.value))

onMounted(async () => {
  try {
    const data = await api.get<{
      scenario: { titleZh: string; titleEn: string } | null
      turns: ReviewTurn[]
      chunks: { textEn: string; intentZh: string }[]
    }>(`/api/sessions/${props.sessionId}/summary`)
    turns.value = data.turns
    chunks.value = data.chunks
    scenario.value = data.scenario
    // The first card opens so the fold is discoverable; the rest stay collapsed.
    if (cards.value.length > 0) expanded.value = new Set([cards.value[0].key])
  } catch (err) {
    failure.value = (err as Error).message
  }
})

function toggle(key: string) {
  const next = new Set(expanded.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  expanded.value = next
}

function jump(turnIndex: number) {
  const card = cards.value.find((item) => item.turnIndex === turnIndex)
  const target = card ? `review-card-${card.key}` : `review-turn-${turnIndex}`
  document.getElementById(target)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}

function chunkUrl(text: string): string {
  return `/api/tts?rate=0.9&text=${encodeURIComponent(text)}`
}
</script>

<template>
  <section class="review">
    <header v-if="scenario" class="head">
      <h2>{{ scenario.titleZh }}</h2>
      <p class="en">{{ scenario.titleEn }}</p>
    </header>

    <p v-if="failure" class="failure">{{ failure }}</p>

    <ol v-if="turns.length" class="timeline" aria-label="轮次时间轴">
      <li v-for="turn in turns" :key="turn.index">
        <button class="stop" type="button" @click="jump(turn.index)">
          <span class="dot" :class="turnMarker(turn)" aria-hidden="true"></span>
          <span class="stop-label">
            第 {{ turn.index + 1 }} 轮 · {{ KIND_LABELS[turn.kind] ?? turn.kind }}
          </span>
          <span class="mark">{{ turnMarker(turn) === 'blocking' ? '有阻塞' : '无错' }}</span>
        </button>
      </li>
    </ol>

    <article
      v-for="card in cards"
      :id="`review-card-${card.key}`"
      :key="card.key"
      class="card"
      :class="{ blocking: card.blocking }"
    >
      <p class="label">你说的</p>
      <p class="said">{{ card.said }}</p>
      <p class="label">能说对</p>
      <p class="sayable">{{ card.sayable }}</p>
      <button class="fold" type="button" :aria-expanded="expanded.has(card.key)" @click="toggle(card.key)">
        {{ expanded.has(card.key) ? '收起详情 ˄' : '展开更多 ˅' }}
      </button>
      <template v-if="expanded.has(card.key)">
        <p class="label">为什么</p>
        <p class="reason">{{ card.reason }}</p>
        <template v-if="card.advanced">
          <p class="label">更地道</p>
          <p class="advanced">{{ card.advanced }}</p>
        </template>
        <AudioButton v-if="card.audioUrl" class="take" :src="card.audioUrl" label="听我的录音" />
      </template>
    </article>

    <section v-if="spoken.length" class="chips">
      <h3>说过的表达</h3>
      <div class="chip-row">
        <span v-for="text in spoken" :key="text" class="chip">{{ text }}</span>
      </div>
    </section>

    <section v-if="chunks.length" class="chips">
      <h3>已沉淀语块</h3>
      <div class="chip-row">
        <span v-for="chunk in chunks" :key="chunk.textEn" class="chip owned">
          <AudioButton :src="chunkUrl(chunk.textEn)" round label="朗读" />
          <span>{{ chunk.textEn }}</span>
        </span>
      </div>
    </section>

    <p class="ai-note">内容由 AI 生成</p>
  </section>
</template>

<style scoped>
.review {
  display: grid;
  gap: var(--space-3);
}

.head h2 {
  margin: 0;
  font-size: var(--font-title);
}

.en {
  margin: 2px 0 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}

.timeline {
  display: grid;
  gap: var(--space-1);
  margin: 0;
  padding: 0;
  list-style: none;
}

.stop {
  display: flex;
  width: 100%;
  min-height: var(--tap);
  align-items: center;
  gap: var(--space-2);
  padding: 0 var(--space-3);
  border: 1px solid var(--c-border);
  border-radius: var(--radius);
  background: var(--c-surface);
  font-family: inherit;
  font-size: var(--font-small);
  text-align: left;
}

.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--c-success);
}

.dot.blocking {
  background: var(--c-danger);
}

.stop-label {
  color: var(--c-text);
}

.mark {
  margin-left: auto;
  color: var(--c-muted);
}

.card {
  display: grid;
  gap: var(--space-1);
  padding: var(--space-4);
  border-left: 3px solid var(--c-border);
  border-radius: var(--radius-lg);
  background: var(--c-surface);
}

.card.blocking {
  border-left-color: var(--c-danger);
}

.label {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}

.said,
.reason,
.advanced {
  margin: 0;
  line-height: 1.5;
}

.sayable {
  margin: 0;
  font-weight: 600;
  line-height: 1.4;
}

.fold {
  justify-self: start;
  min-height: var(--tap);
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--c-primary);
  font-family: inherit;
  font-size: var(--font-small);
}

.take {
  margin-top: var(--space-2);
}

.chips {
  display: grid;
  gap: var(--space-2);
}

.chips h3 {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
  font-weight: 500;
}

.chip-row {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.chip {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-1) var(--space-3);
  border: 1px solid var(--c-border);
  border-radius: 999px;
  background: var(--c-surface);
  font-size: var(--font-small);
  line-height: 1.4;
}

.chip.owned :deep(.audio) {
  width: 32px;
  min-height: 32px;
}

.chip.owned :deep(svg) {
  width: 16px;
  height: 16px;
}

.ai-note {
  margin: 0;
  color: var(--c-muted);
  font-size: 12px;
  text-align: center;
}

.failure {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}
</style>