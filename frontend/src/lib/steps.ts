import type { TaskKind, TurnKind } from './turn'

// The client walks these three turns; feedback and the chunk library are steps of the loop, not
// screens the learner has to pass, so the progress bar counts turns.
export const STEPS: { kind: TurnKind; label: string }[] = [
  { kind: 'listen_retell', label: '听懂' },
  { kind: 'speak_answer', label: '说出口' },
  { kind: 'repeat_after', label: '重说' },
]

export function progressOf(kind: TaskKind): { index: number; total: number; label: string } {
  if (kind === 'settle') {
    return { index: STEPS.length, total: STEPS.length, label: '完成' }
  }
  const found = STEPS.findIndex((step) => step.kind === kind)
  const index = found === -1 ? 0 : found
  return { index, total: STEPS.length, label: STEPS[index].label }
}
