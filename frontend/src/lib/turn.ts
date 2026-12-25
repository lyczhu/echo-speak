export type TurnKind = 'listen_retell' | 'speak_answer' | 'repeat_after'

// A session with nothing left to fix ends on a settle task instead of another turn.
export type TaskKind = TurnKind | 'settle'

// The retell only means something if the sentence is revealed afterwards, so the learner can
// compare what they said with what was actually played.
export function retellVerdict(ok: boolean): string {
  return ok ? '关键信息都听到了' : '关键信息没抓住，再听一遍'
}

// The read-aloud happens with the text on screen, so the verdict is about reading it correctly,
// not about catching it by ear.
export function readAloudVerdict(ok: boolean): string {
  return ok ? '读对了，可以回答问题了' : '还没读对，照着原文再读一遍'
}

// The listening card keeps the recorder available until the read-aloud passes: a failed reading
// is re-recorded in place, never reset back to a fresh retell.
export function listenAction(
  armed: boolean,
  repeated: boolean,
  ok: boolean | null | undefined,
): 'record' | 'next' {
  if (!armed) return 'next'
  return repeated && ok ? 'next' : 'record'
}
