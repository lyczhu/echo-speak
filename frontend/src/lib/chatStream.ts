import { ApiError, errorMessage } from './api'

export type ChatEvent =
  | {
      event: 'asr'
      data: { text: string; confidence: number | null; turnId?: string; retry?: boolean }
    }
  | { event: 'hint'; data: { kind: string; span: string; sayable: string; reasonZh: string } }
  | { event: 'reply'; data: { text: string; audioUrl: string; audioUnavailable?: boolean } }
  | { event: 'turn_end'; data: { turnId: string; audioMs: number } }

export function newUtteranceId(): string {
  return crypto.randomUUID
    ? crypto.randomUUID()
    : `u${Date.now()}${Math.random().toString(16).slice(2)}`
}

export async function postUtterance(
  sessionId: string,
  blob: Blob,
  utteranceId: string,
  durationMs: number,
): Promise<ReadableStream<Uint8Array>> {
  const form = new FormData()
  // The backend derives the container from the file name, so it has to carry the recorder's ext.
  const ext = blob.type.includes('mp4') ? 'mp4' : 'webm'
  form.append('audio', blob, `clip.${ext}`)
  form.append('utteranceId', utteranceId)
  form.append('durationMs', String(durationMs))
  const res = await fetch(`/api/chat/sessions/${sessionId}/utterances`, {
    method: 'POST',
    body: form,
  })
  if (!res.ok || !res.body) {
    throw new ApiError(res.status, errorMessage(await res.text(), res.statusText))
  }
  return res.body
}

export async function* sseEvents(
  reader: ReadableStreamDefaultReader<Uint8Array>,
): AsyncGenerator<ChatEvent> {
  const decoder = new TextDecoder()
  let buffer = ''
  while (true) {
    const { done, value } = await reader.read()
    if (value) buffer += decoder.decode(value, { stream: true })
    // A frame is only complete once its blank line lands, so the tail stays in the buffer: that is
    // what keeps a payload split across two network reads from being parsed as two events.
    const frames = buffer.split('\n\n')
    buffer = frames.pop() ?? ''
    for (const frame of frames) {
      const parsed = parseFrame(frame)
      if (parsed) yield parsed
    }
    if (done) return
  }
}

function parseFrame(frame: string): ChatEvent | null {
  let event = ''
  const data: string[] = []
  for (const line of frame.split('\n')) {
    if (line.startsWith(':')) continue
    if (line.startsWith('event:')) event = line.slice(6).trim()
    else if (line.startsWith('data:')) data.push(line.slice(5).trim())
  }
  if (!event || data.length === 0) return null
  try {
    return { event, data: JSON.parse(data.join('\n')) } as ChatEvent
  } catch {
    // A frame we cannot read is dropped, never shown: a malformed event must not break the flow.
    return null
  }
}
