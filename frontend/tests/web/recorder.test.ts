import { expect, test } from 'vitest'

import { pickMimeType } from '../../src/lib/recorder'

test('prefers mp4 on safari', () => {
  expect(pickMimeType((type) => type === 'audio/mp4')).toBe('audio/mp4')
})

test('falls back to webm where only webm is supported', () => {
  expect(pickMimeType((type) => type.startsWith('audio/webm'))).toBe('audio/webm;codecs=opus')
})

test('throws when the browser records neither container', () => {
  expect(() => pickMimeType(() => false)).toThrow(/no supported audio container/)
})
