<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AudioButton from '../components/AudioButton.vue'
import RecordButton from '../components/RecordButton.vue'
import SessionReview from '../components/SessionReview.vue'
import { api } from '../lib/api'
import { levelLabel } from '../lib/level'
import { STEPS, progressOf } from '../lib/steps'
import { listenAction, retellVerdict, readAloudVerdict } from '../lib/turn'

// Three layers of help on the answer turn: the question itself, what it means, then a sentence to
// say. Each tap is a deliberate crutch, so nothing arrives before it is asked for.
const HINT_LABELS = ['不知道怎么答？看提示', '还是不懂？看中文', '给我一句参考']

type Task = {
  kind: 'listen_retell' | 'speak_answer' | 'repeat_after' | 'settle'
  promptText: string
  hintZh: string
  aiAudioUrl: string
  audioUnavailable?: boolean
  difficulty: number
  stage?: 'listen' | 'answer'
}

type FeedbackItem = {
  type: string
  severity: string
  sayableVersion: string
  reasonZh: string
}

type TurnResult = {
  turnId: string
  transcript: string
  // Only a listening turn reports what was played and whether the retell caught it.
  targetText?: string | null
  retellOk?: boolean | null
  // The answer turn reports when the question was read back instead of answered.
  echo?: boolean
  // The sentence the learner should say again; empty when there is nothing left to fix.
  repeatTarget?: string | null
  analyzePending: boolean
  assessment?: unknown
  assessmentSkipped?: boolean
  feedback: FeedbackItem[]
}

type Hint = {
  questionZh: string
  modelAnswer: string
}

const route = useRoute()
const router = useRouter()

// A new sessionId on the same route reuses this component, so the id has to be reactive;
// otherwise the 15-minute mode keeps drilling the first scene.
const sessionId = computed(() => String(route.params.sessionId))

const task = ref<Task>()
const result = ref<TurnResult>()
// The next task arrives over the wire; until it does, the previous turn's audio must not stay
// clickable, or the learner hears the last clip and it cuts off when the new one replaces it.
const loading = ref(false)
const busy = ref(false)
const failure = ref('')
// The listening turn starts with nothing heard, so the clip is the primary action until it plays.
const heard = ref(false)
// How many hint layers the learner has opened on the answer turn, 0 to 3.
const hintLevel = ref(0)
const hint = ref<Hint>()
const hintLoading = ref(false)
// The retake belongs to the card that produced it: the answer card says the improved sentence
// again, the listening card reads the revealed text back; no second task is fetched.
const target = ref('')
// The feedback and the sentence share one card until the learner asks to copy it; from then on the
// sentence is the only thing on screen.
const showingTarget = ref(false)
const repeated = ref(false)
// ASR mishears are the learner's to correct; the analysis shown stays as it was.
const editingTranscript = ref(false)
const transcriptDraft = ref('')
const savingTranscript = ref(false)
// The coach and the assessment finish after the submit response; poll until they land.
const analyzing = ref(false)
let pollAlive = true
onUnmounted(() => {
  pollAlive = false
})

const progress = computed(() => progressOf(task.value?.kind ?? 'listen_retell', task.value?.stage))
const isListen = computed(() => task.value?.kind === 'listen_retell')
const isAnswer = computed(() => task.value?.kind === 'speak_answer')
const isRepeat = computed(() => task.value?.kind === 'repeat_after')
const isSettle = computed(() => task.value?.kind === 'settle')
const listenPending = computed(
  () => isListen.value && !heard.value && !task.value?.audioUnavailable,
)
// A session resumed mid-retake still arrives as a repeat task; its sentence is the target.
const repeatTarget = computed(() =>
  isRepeat.value ? (task.value?.promptText ?? '') : target.value,
)
// Reading the reference answer is imitation, not answering: only pronunciation is scored, and
// nothing is left to improve afterwards.
const assisted = computed(
  () => isAnswer.value && hintLevel.value > 2 && !result.value && !repeatTarget.value,
)
// Once the sentence stands alone it is the model to copy, not part of a review.
const sentenceOnly = computed(() => isRepeat.value || showingTarget.value)
// The card shows one sentence, so only the reason attached to that sentence applies; a reason for
// another item's sentence would describe a change the learner never sees.
const targetReason = computed(() => {
  const items = result.value?.feedback ?? []
  return (
    items.find((item) => item.sayableVersion === repeatTarget.value)?.reasonZh ??
    items[0]?.reasonZh ??
    ''
  )
})
const reasons = computed(() => (result.value?.feedback ?? []).map((item) => item.reasonZh))
// A scored take can always be taken again: the reference sentence is still there, so saying it a
// second time is the only way to clear a phone that was read wrong.
const scored = computed(() =>
  (result.value?.feedback ?? []).some((item) => item.type === 'pronunciation'),
)
const canRetry = computed(
  () => !isListen.value && (repeated.value || (scored.value && !repeatTarget.value)),
)
// The clip follows what the learner is about to say: the question on a listening or answer turn,
// the sentence to copy once there is one.
const spokenText = computed(
  () => repeatTarget.value || (assisted.value ? (hint.value?.modelAnswer ?? '') : ''),
)
const audioSrc = computed(() =>
  spokenText.value
    ? `/api/tts?rate=0.9&text=${encodeURIComponent(spokenText.value)}`
    : (task.value?.aiAudioUrl ?? ''),
)
const submitKind = computed(() =>
  repeatTarget.value ? 'repeat_after' : (task.value?.kind ?? ''),
)

watch(sessionId, load, { immediate: true })

async function load() {
  task.value = undefined
  result.value = undefined
  heard.value = false
  hintLevel.value = 0
  hint.value = undefined
  target.value = ''
  showingTarget.value = false
  repeated.value = false
  editingTranscript.value = false
  analyzing.value = false
  failure.value = ''
  loading.value = true
  try {
    task.value = await api.get<Task>(`/api/sessions/${sessionId.value}/next`)
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

// The retake can be taken again: the sentence is still what the feedback asked for, and the
// server accepts another take against the same target.
function retry() {
  result.value = undefined
  repeated.value = false
  failure.value = ''
}

// One tap per layer. The question is already on the client; the translation and the model answer
// are generated together on the second tap and kept, so the third tap costs nothing.
async function moreHint() {
  if (hintLevel.value === 0) {
    hintLevel.value = 1
    return
  }
  if (hintLevel.value === 1) {
    if (!hint.value) {
      hintLoading.value = true
      try {
        hint.value = await api.post<Hint>(`/api/sessions/${sessionId.value}/hint`, {})
      } catch (err) {
        failure.value = (err as Error).message
        return
      } finally {
        hintLoading.value = false
      }
    }
    hintLevel.value = 2
    return
  }
  if (hintLevel.value === 2) hintLevel.value = 3
}

async function nextSession() {
  busy.value = true
  failure.value = ''
  try {
    await api.patch(`/api/sessions/${sessionId.value}`, {})
    router.replace('/')
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    busy.value = false
  }
}

// Two taps in one session drop the level immediately; the server decides, the page reloads.
async function misunderstood() {
  busy.value = true
  try {
    await api.post<{ difficulty: number }>(`/api/sessions/${sessionId.value}/misunderstood`, {})
    await load()
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    busy.value = false
  }
}

function startEditTranscript() {
  transcriptDraft.value = result.value?.transcript ?? ''
  editingTranscript.value = true
}

async function saveTranscript() {
  if (!result.value) return
  savingTranscript.value = true
  failure.value = ''
  try {
    const got = await api.patch<{ transcript: string; retellOk: boolean | null }>(
      `/api/turns/${result.value.turnId}/transcript`,
      { text: transcriptDraft.value },
    )
    result.value.transcript = got.transcript
    result.value.retellOk = got.retellOk
    editingTranscript.value = false
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    savingTranscript.value = false
  }
}

async function pollFeedback(turnId: string, kind: string) {
  analyzing.value = true
  try {
    while (pollAlive) {
      const fb = await api.get<{
        analyzePending: boolean
        assessment: unknown
        assessmentSkipped: boolean
        repeatTarget: string | null
        items: FeedbackItem[]
      }>(`/api/turns/${turnId}/feedback`)
      if (!fb.analyzePending) {
        // A retry or a new task may have replaced the card while the analysis was running.
        if (result.value?.turnId === turnId) {
          result.value.feedback = fb.items
          result.value.assessment = fb.assessment
          result.value.assessmentSkipped = fb.assessmentSkipped
          result.value.repeatTarget = fb.repeatTarget
          result.value.analyzePending = false
          if (kind === 'speak_answer' && fb.repeatTarget) target.value = fb.repeatTarget
        }
        break
      }
      await new Promise((resolve) => setTimeout(resolve, 1500))
    }
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    analyzing.value = false
  }
}

async function onRecorded({ blob, ext, ms }: { blob: Blob; ext: string; ms: number }) {
  if (!task.value) return
  // An empty recording has nothing to transcribe; sending it would only reach the providers as a
  // zero-byte file and come back as a server error.
  if (!blob.size) {
    failure.value = '没有录到声音，请再说一次'
    return
  }
  busy.value = true
  failure.value = ''
  const kind = submitKind.value
  const form = new FormData()
  form.set('audio', new File([blob], `clip.${ext}`, { type: blob.type }))
  form.set('sessionId', sessionId.value)
  form.set('kind', kind)
  form.set('durationMs', String(ms))
  form.set('assisted', String(kind === 'speak_answer' && assisted.value))
  try {
    const data = await api.postForm<TurnResult>('/api/turns', form)
    if (kind === 'repeat_after') repeated.value = true
    // The retake happens on this card, so the target has to be kept here rather than fetched
    // from the next task.
    if (kind === 'speak_answer' && data.repeatTarget) target.value = data.repeatTarget
    // A missed retell is read back on this same card once the original text is revealed.
    if (kind === 'listen_retell' && data.retellOk === false && data.targetText) {
      target.value = data.targetText
    }
    result.value = data
    if (data.analyzePending) void pollFeedback(data.turnId, kind)
  } catch (err) {
    failure.value = (err as Error).message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="drill">
    <header class="top">
      <button class="back" type="button" aria-label="返回" @click="router.back()">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7" /></svg>
      </button>
      <ol
        class="steps"
        :aria-label="isSettle ? '已完成' : `第 ${progress.index + 1} 步，共 ${progress.total} 步`"
      >
        <li
          v-for="(step, index) in STEPS"
          :key="step.kind"
          :class="{ done: index < progress.index, current: index === progress.index }"
        />
      </ol>
      <span class="level">{{ task ? levelLabel(task.difficulty) : '-' }}</span>
      <button
        v-if="isListen && !result && !task?.audioUnavailable"
        class="quiet"
        type="button"
        :disabled="busy"
        @click="misunderstood"
      >
        听不懂
      </button>
    </header>

    <p v-if="failure" class="failure">{{ failure }}</p>
    <p v-if="loading" class="loading">加载中…</p>
    <p v-if="busy && !result" class="progress-note">正在识别…</p>
    <p v-if="analyzing" class="progress-note">正在评测…</p>

    <template v-if="task">
      <!-- The listening turn has nothing to show but what to do with the clip. -->
      <article v-if="isListen && !result" class="task">
        <p class="step">{{ progress.label }}</p>
        <p class="hint">{{ task.hintZh }}</p>
        <template v-if="task.audioUnavailable">
          <p class="degraded">音频暂不可用，先看文字。</p>
          <p class="label">原文</p>
          <p class="question">{{ task.promptText }}</p>
        </template>
      </article>

      <!-- The answer turn: the question is withheld until asked for, one layer at a time. -->
      <article v-if="isAnswer && !result && !sentenceOnly" class="task">
        <p class="step">{{ progress.label }}</p>
        <p class="hint">{{ task.hintZh }}</p>
        <template v-if="hintLevel > 0">
          <p class="label">问题</p>
          <p class="question">{{ task.promptText }}</p>
        </template>
        <template v-if="hintLevel > 1 && hint">
          <p class="label">意思</p>
          <p class="meaning">{{ hint.questionZh }}</p>
        </template>
        <template v-if="hintLevel > 2 && hint">
          <p class="label">参考</p>
          <p class="sayable">{{ hint.modelAnswer }}</p>
          <p class="hint">照着说一遍就行，这一轮只看发音</p>
        </template>
        <button
          v-if="hintLevel < 3"
          class="quiet"
          type="button"
          :disabled="hintLoading"
          @click="moreHint"
        >
          {{ HINT_LABELS[hintLevel] }}
        </button>
      </article>

      <!-- A session resumed mid-retake, or a retake that was asked for again, lands here: the
           sentence to copy and nothing else. -->
      <article v-if="sentenceOnly && repeatTarget" class="task">
        <p class="step">{{ task?.stage === 'listen' ? '照着读一遍' : '改后再说' }}</p>
        <h2 class="sayable">{{ repeatTarget }}</h2>
      </article>

      <template v-if="result">
        <!-- A review keeps the answer, the sentence and the reason together; once the learner is
             copying the sentence, only the sentence stays. -->
        <article v-if="!sentenceOnly" class="line">
          <p class="label">你说的</p>
          <template v-if="!editingTranscript">
            <p class="said">{{ result.transcript }}</p>
            <button class="quiet edit" type="button" @click="startEditTranscript">
              识别有误？修正
            </button>
          </template>
          <template v-else>
            <textarea
              v-model="transcriptDraft"
              class="transcript-input"
              rows="2"
              aria-label="修正转写文本"
            ></textarea>
            <div class="edit-row">
              <button
                class="quiet"
                type="button"
                :disabled="savingTranscript"
                @click="saveTranscript"
              >
                保存修正
              </button>
              <button class="quiet" type="button" @click="editingTranscript = false">
                取消
              </button>
            </div>
          </template>
        </article>
        <p v-if="result.echo && !sentenceOnly" class="echo">
          这像是在重复我的问题。用一句自己的话回答它，语法不完美也没关系。
        </p>
        <p v-if="result.analyzePending && !analyzing" class="pending">
          本次只保存了录音，反馈稍后重算，可以继续下一句。
        </p>
        <p v-if="result.assessmentSkipped" class="assessment-note">
          本次未评发音，只看了内容。
        </p>

        <template v-if="isListen">
          <article v-if="!showingTarget" class="verdict" :class="{ hit: result.retellOk }">
            <p class="verdict-line">
              {{
                repeatTarget && repeated
                  ? readAloudVerdict(Boolean(result.retellOk))
                  : retellVerdict(Boolean(result.retellOk))
              }}
            </p>
            <template v-if="result.targetText">
              <p class="label">原文</p>
              <p class="origin">{{ result.targetText }}</p>
            </template>
          </article>
          <p v-if="repeatTarget && !repeated" class="hint">照着原文读一遍，读对再进回答关</p>
        </template>

        <article v-else-if="!sentenceOnly && repeatTarget" class="task">
          <p class="step">这样说</p>
          <h2 class="sayable">{{ repeatTarget }}</h2>
          <template v-if="targetReason">
            <p class="label">为什么</p>
            <p class="reason">{{ targetReason }}</p>
          </template>
        </article>

        <!-- A retake or a reading take is scored phone by phone, never rewritten. -->
        <p v-if="reasons.length && !isListen && (sentenceOnly || !repeatTarget)" class="score">
          {{ reasons.join('；') }}
        </p>
        <button v-if="canRetry" class="quiet retry" type="button" :disabled="busy" @click="retry">
          再说一遍
        </button>
      </template>

      <!-- The settle step is the result page: timeline, folded error cards and what was earned. -->
      <SessionReview v-if="isSettle" :session-id="sessionId" />
    </template>

    <div v-if="task" class="actions">
      <template v-if="isSettle">
        <button class="primary" type="button" :disabled="busy" @click="nextSession">
          完成本次练习
        </button>
      </template>
      <template v-else-if="!result">
        <AudioButton
          v-if="!task.audioUnavailable"
          :key="audioSrc"
          class="bar-audio"
          :src="audioSrc"
          :primary="listenPending"
          @started="heard = true"
        />
        <RecordButton :disabled="busy" :quiet="listenPending" @recorded="onRecorded" />
      </template>
      <template v-else-if="isListen">
        <AudioButton
          v-if="!task.audioUnavailable"
          :key="audioSrc"
          class="bar-audio"
          :src="audioSrc"
          label="再听一遍"
        />
        <RecordButton
          v-if="listenAction(Boolean(repeatTarget), repeated, result?.retellOk) === 'record'"
          :disabled="busy"
          @recorded="onRecorded"
        />
        <button v-else class="primary" type="button" :disabled="busy" @click="load()">
          下一步
        </button>
      </template>
      <template v-else-if="repeatTarget && !sentenceOnly">
        <button class="primary" type="button" :disabled="busy" @click="showingTarget = true">
          照着说一遍
        </button>
      </template>
      <template v-else-if="repeatTarget">
        <AudioButton
          v-if="!task.audioUnavailable"
          :key="audioSrc"
          class="bar-audio"
          :src="audioSrc"
        />
        <RecordButton v-if="!repeated" :disabled="busy" @recorded="onRecorded" />
        <button v-else class="primary" type="button" :disabled="busy" @click="nextSession">
          完成本次练习
        </button>
      </template>
      <template v-else>
        <button class="primary" type="button" :disabled="busy" @click="nextSession">
          完成本次练习
        </button>
      </template>
    </div>
  </section>
</template>

<style scoped>
.drill {
  /* Fills the shell so the action bar can sit at the bottom even on a short turn, and keeps the
     bar in flow: a fixed bar is dropped by mobile browsers that paint their own toolbar. */
  flex: 1 0 auto;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  /* The bar's negative margin reaches through the shell's bottom padding, so the page needs no
     padding of its own at the end. */
  padding-bottom: 0;
}

.top {
  position: sticky;
  top: 0;
  z-index: 2;
  display: flex;
  align-items: center;
  gap: var(--space-2);
  margin: 0 calc(var(--space-4) * -1);
  padding: var(--space-2) var(--space-4);
  background: var(--c-bg);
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

.steps {
  display: flex;
  flex: 1;
  gap: var(--space-1);
  margin: 0;
  padding: 0;
  list-style: none;
}

.steps li {
  flex: 1;
  height: 4px;
  border-radius: 2px;
  background: var(--c-border);
}

.steps li.done {
  background: var(--c-primary);
  opacity: 0.4;
}

.steps li.current {
  background: var(--c-primary);
}

.level {
  color: var(--c-muted);
  font-size: var(--font-small);
}

.task {
  display: grid;
  gap: var(--space-3);
  padding: var(--space-4);
  border-radius: var(--radius-lg);
  background: var(--c-surface);
}

.step {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}

.sayable {
  margin: 0;
  font-size: var(--font-sayable);
  font-weight: 600;
  line-height: 1.4;
}

.hint {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}

/* The reason is what the sentence changes; it reads as content, not as a second label. */
.reason {
  margin: 0;
  line-height: 1.5;
}

.quiet {
  justify-self: start;
  min-height: var(--tap);
  padding: 0 var(--space-3);
  border: 1px solid var(--c-border);
  border-radius: var(--radius);
  background: transparent;
  color: var(--c-muted);
  font-family: inherit;
  font-size: var(--font-small);
}

/* Sits under the score in the page column, so it takes its own width instead of the row. */
.retry {
  align-self: start;
}

.line {
  display: grid;
  gap: var(--space-1);
  padding: var(--space-4);
  border-radius: var(--radius-lg);
  background: var(--c-surface);
}

.label {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}

.said {
  margin: 0;
}

.edit {
  justify-self: start;
  min-height: 32px;
  font-size: 12px;
}

.transcript-input {
  width: 100%;
  padding: var(--space-2);
  border: 1px solid var(--c-border);
  border-radius: var(--radius);
  background: var(--c-bg);
  color: var(--c-text);
  font-family: inherit;
  font-size: var(--font-body);
  resize: vertical;
}

.edit-row {
  display: flex;
  gap: var(--space-2);
}

.meaning {
  margin: 0;
  line-height: 1.5;
}

.question {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-title);
  line-height: 1.4;
}

.echo {
  margin: 0;
  padding: var(--space-4);
  border-left: 3px solid var(--c-danger);
  border-radius: var(--radius-lg);
  background: var(--c-surface);
}

.verdict {
  display: grid;
  gap: var(--space-1);
  padding: var(--space-4);
  border-left: 3px solid var(--c-danger);
  border-radius: var(--radius-lg);
  background: var(--c-surface);
}

.verdict.hit {
  border-left-color: var(--c-success);
}

.verdict-line {
  margin: 0;
}

.verdict:not(.hit) .verdict-line {
  color: var(--c-danger);
}

.origin {
  margin: 0;
  font-size: var(--font-title);
  line-height: 1.4;
}

.pending {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}

.assessment-note {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}

.degraded {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}

.score {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}

.actions {
  position: sticky;
  bottom: 0;
  display: flex;
  gap: var(--space-3);
  margin: auto calc(var(--space-4) * -1) calc(var(--space-4) * -1);
  padding: var(--space-3) var(--space-4) calc(var(--space-3) + var(--safe-bottom));
  border-top: 1px solid var(--c-border);
  background: var(--c-surface);
}

.actions > * {
  flex: 1;
}

.actions .bar-audio {
  flex: 0 0 auto;
}

.primary {
  min-height: var(--tap-primary);
  border: 0;
  border-radius: 999px;
  background: var(--c-primary);
  color: #fff;
  font-family: inherit;
  font-size: var(--font-body);
}

.primary:disabled {
  opacity: 0.5;
}

.failure {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--font-small);
}

.loading {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}

.progress-note {
  margin: 0;
  color: var(--c-muted);
  font-size: var(--font-small);
}
</style>
