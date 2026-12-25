export type ReviewFeedback = {
  type: string
  severity: string
  span?: string | null
  sayableVersion: string
  advancedVersion?: string | null
  reasonZh: string
}

export type ReviewTurn = {
  index: number
  kind: string
  transcript: string
  targetText?: string | null
  retellOk?: boolean | null
  audioUrl: string
  feedback: ReviewFeedback[]
}

export type ReviewCard = {
  key: string
  turnIndex: number
  said: string
  sayable: string
  advanced: string
  reason: string
  audioUrl: string
  blocking: boolean
}

export const KIND_LABELS: Record<string, string> = {
  listen_retell: '听',
  speak_answer: '答',
  repeat_after: '重说',
}

// One card per feedback item: the original sentence plus the version to say back; the reason,
// the polish line and the recording stay folded until asked for.
export function reviewCards(turns: ReviewTurn[]): ReviewCard[] {
  return turns.flatMap((turn) =>
    turn.feedback.map((item, i) => ({
      key: `${turn.index}-${i}`,
      turnIndex: turn.index,
      said: turn.transcript,
      sayable: item.sayableVersion,
      advanced: item.advancedVersion ?? '',
      reason: item.reasonZh,
      audioUrl: turn.audioUrl,
      blocking: item.severity === 'blocking',
    })),
  )
}

export function turnMarker(turn: ReviewTurn): 'blocking' | 'clean' {
  return turn.feedback.some((item) => item.severity === 'blocking') ? 'blocking' : 'clean'
}

// The reviewed sentence stays due until the background analysis moves its schedule, so advancing
// before that analysis lands would serve the same sentence again.
export function reviewAdvanceBlocked(
  result: { analyzePending: boolean } | undefined,
  busy: boolean,
): boolean {
  return busy || !result || result.analyzePending
}

// What the learner actually said this session, deduped: the read-only chips.
export function spokenExpressions(turns: ReviewTurn[]): string[] {
  return [...new Set(turns.map((turn) => turn.transcript.trim()).filter(Boolean))]
}