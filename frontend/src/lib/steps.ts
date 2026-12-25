import type { TaskKind, TurnKind } from './turn'

// The loop has two stages: hear one sentence, then answer it. The retake lives inside the answer
// stage, because saying the improved sentence is still the same answer.
export const STEPS: { kind: TurnKind; label: string }[] = [
  { kind: 'listen_retell', label: '听懂' },
  { kind: 'speak_answer', label: '说出口' },
]

export function progressOf(kind: TaskKind, stage?: string): { index: number; total: number; label: string } {
  if (kind === 'settle') {
    return { index: STEPS.length, total: STEPS.length, label: '完成' }
  }
  // A repeat task reaches the client when a session is resumed mid-retake. The listening
  // read-aloud is the uptake of the listening turn; the answer retake belongs to the answer.
  if (kind === 'repeat_after') {
    const index = stage === 'listen' ? 0 : 1
    return { index, total: STEPS.length, label: STEPS[index].label }
  }
  const found = STEPS.findIndex((step) => step.kind === kind)
  const index = found === -1 ? 0 : found
  return { index, total: STEPS.length, label: STEPS[index].label }
}
