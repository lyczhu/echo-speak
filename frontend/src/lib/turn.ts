export type TurnKind = 'listen_retell' | 'speak_answer' | 'repeat_after'

// A session with nothing left to fix ends on a settle task instead of another turn.
export type TaskKind = TurnKind | 'settle'

// The retell only means something if the sentence is revealed afterwards, so the learner can
// compare what they said with what was actually played.
export function retellVerdict(ok: boolean): string {
  return ok ? '关键信息都听到了' : '关键信息没抓住，再听一遍'
}
