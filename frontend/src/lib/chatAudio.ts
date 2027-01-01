// Sentences are played one after another, never on top of each other: the reply arrives as several
// clips at once, and starting them all on arrival made the partner talk over himself.
export function createAudioQueue(onPlaying?: (playing: boolean) => void) {
  const list: string[] = []
  let current: HTMLAudioElement | null = null
  let playing = false
  const waiters: (() => void)[] = []

  // A replay is the same sound as the live reply, so the stage animates off the queue rather than
  // off the conversation phase; every start and end is reported once.
  function setPlaying(state: boolean) {
    if (playing === state) return
    playing = state
    onPlaying?.(state)
  }

  function settle() {
    if (playing || list.length) return
    waiters.splice(0).forEach((resolve) => resolve())
  }

  function next() {
    const url = list.shift()
    if (!url) {
      setPlaying(false)
      settle()
      return
    }
    setPlaying(true)
    const audio = new Audio(url)
    current = audio
    const done = () => {
      if (current === audio) current = null
      next()
    }
    audio.onended = done
    audio.onerror = done
    void audio.play().catch(done)
  }

  return {
    play(url: string) {
      if (!url) return
      list.push(url)
      if (!playing) next()
    },
    stop() {
      list.length = 0
      current?.pause()
      current = null
      setPlaying(false)
      settle()
    },
    playing() {
      return playing || list.length > 0
    },
    wait(): Promise<void> {
      return playing || list.length
        ? new Promise((resolve) => waiters.push(resolve))
        : Promise.resolve()
    },
  }
}

export async function openStream(): Promise<MediaStream> {
  if (!navigator.mediaDevices?.getUserMedia) {
    throw new Error('这个地址不能录音，请用 https 或 localhost 打开')
  }
  return navigator.mediaDevices.getUserMedia({
    // Echo cancellation keeps the partner's own voice out of the take on speaker phone.
    audio: { echoCancellation: true, noiseSuppression: true },
  })
}

export function closeStream(stream?: MediaStream) {
  stream?.getTracks().forEach((track) => track.stop())
}

// A recording made on a phone microphone sits well below the level of the synthesised partner, so it
// is played back with gain: the same clip then sounds the same in the chat and in the report.
export async function playClip(url: string, gain = 2.2): Promise<void> {
  try {
    const data = await (await fetch(url)).arrayBuffer()
    const context = new AudioContext()
    const buffer = await context.decodeAudioData(data)
    const source = context.createBufferSource()
    source.buffer = buffer
    const amp = context.createGain()
    amp.gain.value = gain
    source.connect(amp).connect(context.destination)
    source.start()
    await new Promise<void>((resolve) => {
      source.onended = () => resolve()
    })
    await context.close()
  } catch {
    // A container the browser will not decode still plays at its own level rather than not at all.
    const audio = new Audio(url)
    await audio.play().catch(() => undefined)
  }
}

// One MediaRecorder per sentence over a single open stream: a new getUserMedia call would ask for
// permission again on every turn (and iOS is known to do exactly that).
export function recordSentence(stream: MediaStream) {
  const mimeType = ['audio/mp4', 'audio/webm;codecs=opus', 'audio/webm'].find((type) =>
    MediaRecorder.isTypeSupported(type),
  )
  if (!mimeType) throw new Error('no supported audio container in this browser')
  const recorder = new MediaRecorder(stream, { mimeType })
  const chunks: Blob[] = []
  let startedAt = 0

  return {
    async start() {
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunks.push(event.data)
      }
      recorder.start()
      startedAt = performance.now()
    },

    async stop(): Promise<{ blob: Blob; ext: string; durationMs: number }> {
      const stopped = new Promise<void>((resolve) => {
        recorder.onstop = () => resolve()
      })
      if (recorder.state !== 'inactive') recorder.stop()
      await stopped
      return {
        blob: new Blob(chunks, { type: mimeType }),
        ext: mimeType.includes('mp4') ? 'mp4' : 'webm',
        durationMs: Math.round(performance.now() - startedAt),
      }
    },
  }
}
