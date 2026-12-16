export type TurnKind = 'listen_retell' | 'speak_answer' | 'repeat_after'

// A session with nothing left to fix ends on a settle task instead of another turn.
export type TaskKind = TurnKind | 'settle'

// Only the repeat turn shows its sentence: that one is the model to copy. The listening turn
// trains the ear, and the answer turn expects an answer, so handing over the English there turns
// both into reading aloud.
export function showsPrompt(kind: TaskKind): boolean {
  return kind === 'repeat_after'
}

// The retell only means something if the sentence is revealed afterwards, so the learner can
// compare what they said with what was actually played.
export function retellVerdict(ok: boolean): string {
  return ok ? '关键信息都听到了' : '关键信息没抓住，再听一遍'
}
