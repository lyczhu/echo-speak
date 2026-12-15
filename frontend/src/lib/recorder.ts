// mp4 is offered by Safari and by current Chrome (as opus inside mp4, which the backend's ffmpeg
// decodes), so it wins whenever it is available; webm covers browsers that do not record mp4.
const CANDIDATES = ['audio/mp4', 'audio/webm;codecs=opus', 'audio/webm'] as const

export function pickMimeType(supported: (type: string) => boolean): string {
  const found = CANDIDATES.find((type) => supported(type))
  if (!found) throw new Error('no supported audio container in this browser')
  return found
}

export function createRecorder() {
  let recorder: MediaRecorder | undefined
  let chunks: Blob[] = []
  let startedAt = 0
  let chosenMime = ''
  let wakeLock: { release(): Promise<void> } | undefined

  // The phone dims the screen during a long answer otherwise, and a locked screen pauses the
  // recording. A refusal here is not fatal, so every failure path returns undefined.
  async function keepScreenAwake() {
    try {
      return await navigator.wakeLock?.request('screen')
    } catch {
      return undefined
    }
  }

  return {
    async start() {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const mimeType = pickMimeType((type) => MediaRecorder.isTypeSupported(type))
      chosenMime = mimeType
      recorder = new MediaRecorder(stream, { mimeType })
      chunks = []
      startedAt = Date.now()
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunks.push(event.data)
      }
      recorder.start()
      wakeLock = await keepScreenAwake()
    },

    async stop(): Promise<{ blob: Blob; ext: string }> {
      const active = recorder
      if (!active) throw new Error('recorder was not started')
      const stopped = new Promise<void>((resolve) => {
        active.onstop = () => resolve()
      })
      active.stop()
      active.stream.getTracks().forEach((track) => track.stop())
      await stopped
      recorder = undefined
      await wakeLock?.release().catch(() => undefined)
      wakeLock = undefined
      // The type chosen at start is what the backend has to decode; some browsers report an
      // empty mimeType once the recorder has stopped.
      const type = chosenMime || active.mimeType
      return { blob: new Blob(chunks, { type }), ext: type.includes('mp4') ? 'mp4' : 'webm' }
    },

    elapsedMs() {
      return startedAt ? Date.now() - startedAt : 0
    },
  }
}
