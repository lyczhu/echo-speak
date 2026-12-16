import type { TaskKind, TurnKind } from './turn'

// The loop has two stages: hear one sentence, then answer it. The retake lives inside the answer
// stage, because saying the improved sentence is still the same answer.
export const STEPS: { kind: TurnKind; label: string }[] = [
  { kind: 'listen_retell', label: '听懂' },
  { kind: 'speak_answer', label: '说出口' },
]

export function progressOf(kind: TaskKind): { index: number; total: number; label: string } {
  if (kind === 'settle') {
    return { index: STEPS.length, total: STEPS.length, label: '完成' }
  }
  // A repeat task only reaches the client when a session is resumed mid-retake; it is the same
  // stage as the answer that produced it.
  if (kind === 'repeat_after') {
    return { index: 1, total: STEPS.length, label: '说出口' }
  }
  const found = STEPS.findIndex((step) => step.kind === kind)
  const index = found === -1 ? 0 : found
  return { index, total: STEPS.length, label: STEPS[index].label }
}
