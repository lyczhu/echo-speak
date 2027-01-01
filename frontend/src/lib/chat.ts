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

/** The roleplay header counts the goal points reached; free chat has none to count. */
export function goalLabel(progress: { done: number; total: number } | null): string {
  if (!progress || progress.total <= 0) return ''
  return `目标 ${progress.done}/${progress.total}`
}

const FREE_ROUND_CAP = 8

/** The partner may offer to wrap up at the soft limit, or at the free chat's round cap. Free chat's
 * soft limit is also its stop, so only the round cap can propose there. */
export function shouldPropose(
  msLeft: number,
  softMs: number,
  turnCount: number,
  mode: string,
  extended: boolean,
): boolean {
  if (extended) return false
  if (mode === 'free') return turnCount >= FREE_ROUND_CAP
  return msLeft > 0 && msLeft <= softMs
}

/** One line above the button once the hard stop is under a minute away. */
export function noticeLabel(msLeft: number): string {
  return msLeft > 0 && msLeft <= 60_000 ? '还有不到 1 分钟，说完这句就收尾' : ''
}

/** Silence escalates in two steps: a larger button at five seconds, a nudge at ten. */
export function silenceStage(msSilent: number): 0 | 1 | 2 {
  if (msSilent >= 10_000) return 2
  if (msSilent >= 5_000) return 1
  return 0
}

const SHOW_TEXT_KEY = 'echo.chat.showText'

/** Which view the learner left the chat in; a browser that blocks storage just forgets it. */
export function readShowText(): boolean {
  try {
    return globalThis.localStorage?.getItem(SHOW_TEXT_KEY) === 'on'
  } catch {
    return false
  }
}

export function saveShowText(on: boolean): void {
  try {
    globalThis.localStorage?.setItem(SHOW_TEXT_KEY, on ? 'on' : 'off')
  } catch {
    // Storage is optional: the switch still works for the page the learner is on.
  }
}
