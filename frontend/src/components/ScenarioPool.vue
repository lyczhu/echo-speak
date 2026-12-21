<script setup lang="ts">
import { computed } from 'vue'

export type ScenarioCard = {
  slug: string
  domain: string
  titleZh: string
  titleEn: string
}

const props = defineProps<{ scenarios: ScenarioCard[]; modelValue: string[] }>()
const emit = defineEmits<{ 'update:modelValue': [slugs: string[]] }>()

const DOMAIN_LABELS: Record<string, string> = {
  daily: '日常生活',
  dev: '开发协作',
  client: '客户沟通',
  job: '求职面试',
}

const groups = computed(() =>
  ['daily', 'dev', 'client', 'job']
    .map((domain) => ({
      domain,
      label: DOMAIN_LABELS[domain] ?? domain,
      items: props.scenarios.filter((row) => row.domain === domain),
    }))
    .filter((group) => group.items.length > 0),
)

function selected(slug: string): boolean {
  return props.modelValue.includes(slug)
}

function toggle(slug: string) {
  emit(
    'update:modelValue',
    selected(slug)
      ? props.modelValue.filter((item) => item !== slug)
      : [...props.modelValue, slug],
  )
}
</script>

<template>
  <div class="pool">
    <div class="quick">
      <button class="link" type="button" @click="emit('update:modelValue', scenarios.map((s) => s.slug))">
        全选
      </button>
      <button class="link" type="button" @click="emit('update:modelValue', [])">清空</button>
      <span class="count">已选 {{ modelValue.length }} / {{ scenarios.length }}</span>
    </div>

    <section v-for="group in groups" :key="group.domain" class="group">
      <h3>{{ group.label }}</h3>
      <div class="chips">
        <button
          v-for="item in group.items"
          :key="item.slug"
          class="chip"
          :class="{ on: selected(item.slug) }"
          type="button"
          :aria-pressed="selected(item.slug)"
          @click="toggle(item.slug)"
        >
          <strong>{{ item.titleZh }}</strong>
          <small>{{ item.titleEn }}</small>
        </button>
      </div>
    </section>

    <p class="note">不选则按全部场景安排；练习顺序由到期复习与薄弱点决定。</p>
  </div>
</template>

<style scoped>
.pool {
  display: grid;
  gap: var(--space-3);
}

.quick {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.link {
  min-height: var(--tap);
  padding: 0 var(--space-2);
  border: 0;
  background: transparent;
  color: var(--c-primary);
  font-family: inherit;
  font-size: var(--font-small);
}

.count {
  margin-left: auto;
  color: var(--c-muted);
  font-size: var(--font-small);
}

.group {
  display: grid;
  gap: var(--space-2);
}

h3 {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
  font-weight: 500;
}

.chips {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-2);
}

.chip {
  display: grid;
  gap: 2px;
  min-height: var(--tap);
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--c-border);
  border-radius: var(--radius);
  background: var(--c-surface);
  text-align: left;
  font-family: inherit;
}

.chip strong {
  color: var(--c-text);
  font-size: var(--font-body);
  font-weight: 500;
}

.chip small {
  color: var(--c-muted);
  font-size: 12px;
}

.chip.on {
  border-color: var(--c-primary);
  background: #eef3ff;
}

.chip.on strong {
  color: var(--c-primary);
}

.note {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}
</style>