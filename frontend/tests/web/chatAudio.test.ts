import { afterEach, expect, test, vi } from 'vitest'

import { createAudioQueue } from '../../src/lib/chatAudio'

class SilentAudio {
  onended: (() => void) | null = null
  onerror: (() => void) | null = null

  play() {
    return Promise.resolve()
  }

  pause() {}
}

function stubAudio(): SilentAudio[] {
  const made: SilentAudio[] = []
  vi.stubGlobal(
    'Audio',
    class extends SilentAudio {
      constructor() {
        super()
        made.push(this)
      }
    },
  )
  return made
}

afterEach(() => {
  vi.unstubAllGlobals()
})

test('the queue reports the voice from its first clip to its last', () => {
  const clips = stubAudio()
  const states: boolean[] = []
  const queue = createAudioQueue((playing) => states.push(playing))

  queue.play('/a.mp3')
  queue.play('/b.mp3')
  expect(states).toEqual([true])

  clips[0].onended?.()
  // The second clip is already queued, so the partner never reads as silent in between.
  expect(states).toEqual([true])
  clips[1].onended?.()

  expect(states).toEqual([true, false])
  expect(queue.playing()).toBe(false)
})

test('stopping the queue reports silence at once', () => {
  stubAudio()
  const states: boolean[] = []
  const queue = createAudioQueue((playing) => states.push(playing))

  queue.play('/a.mp3')
  queue.stop()

  expect(states).toEqual([true, false])
  expect(queue.playing()).toBe(false)
})
