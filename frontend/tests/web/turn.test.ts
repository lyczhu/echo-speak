import { expect, test } from 'vitest'

import { retellVerdict, showsPrompt } from '../../src/lib/turn'

test('the listening turn never shows the sentence it plays', () => {
  expect(showsPrompt('listen_retell')).toBe(false)
})

test('the answer and repeat turns show their prompt text', () => {
  expect(showsPrompt('speak_answer')).toBe(true)
  expect(showsPrompt('repeat_after')).toBe(true)
})

test('the verdict distinguishes a caught sentence from a missed one', () => {
  expect(retellVerdict(true)).not.toBe(retellVerdict(false))
})
