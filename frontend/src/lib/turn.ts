export type TurnKind = 'listen_retell' | 'speak_answer' | 'repeat_after'

// The listening turn trains the ear: its sentence is only ever shown in the result, as what was
// actually played, so the turn cannot collapse into reading aloud.
export function showsPrompt(kind: TurnKind): boolean {
  return kind !== 'listen_retell'
}

// The retell only means something if the sentence is revealed afterwards, so the learner can
// compare what they said with what was actually played.
export function retellVerdict(ok: boolean): string {
  return ok ? '关键信息都听到了' : '关键信息没抓住，再听一遍'
}
