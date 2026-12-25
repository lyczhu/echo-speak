import { expect, test } from 'vitest'

import { listenAction, readAloudVerdict, retellVerdict } from '../../src/lib/turn'

test('the verdict distinguishes a caught sentence from a missed one', () => {
  expect(retellVerdict(true)).not.toBe(retellVerdict(false))
})

test('the read-aloud verdict tells the learner whether the reading passed', () => {
  expect(readAloudVerdict(true)).not.toBe(readAloudVerdict(false))
  expect(readAloudVerdict(false)).not.toBe(retellVerdict(false))
})

test('the listening card keeps the recorder until the reading passes', () => {
  expect(listenAction(false, false, null)).toBe('next')
  expect(listenAction(true, false, null)).toBe('record')
  expect(listenAction(true, true, false)).toBe('record')
  expect(listenAction(true, true, true)).toBe('next')
})
