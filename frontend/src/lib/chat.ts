export type Phase =
  | 'opening'
  | 'ai_speaking'
  | 'listening'
  | 'transcribing'
  | 'thinking'
  | 'closing'
  | 'review'

// One button carries the whole turn, so its label is the only status the learner has to read.
// transcribing and thinking share a label on purpose: two separate waits read as a stall.
export function phaseAction(phase: string, armed: boolean): { label: string; disabled: boolean } {
  if (phase === 'opening') return { label: '正在准备…', disabled: true }
  if (phase === 'ai_speaking') return { label: '打断，我来接', disabled: false }
  if (phase === 'transcribing' || phase === 'thinking') return { label: '识别中', disabled: true }
  if (phase === 'closing') return { label: '收尾中…', disabled: true }
  if (phase !== 'listening') return { label: '本次对话已结束', disabled: true }
  return armed
    ? { label: '在录音，点一下结束', disabled: false }
    : { label: '点一下，开始说话', disabled: false }
}

export function remainingLabel(msLeft: number): string {
  const total = Math.max(0, Math.round(msLeft / 1000))
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`
}

export function isUrgent(msLeft: number, softMs: number): boolean {
  return msLeft <= Math.min(60_000, softMs)
}
