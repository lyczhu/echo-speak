import { expect, test } from 'vitest'

import { retellVerdict, showsPrompt } from '../../src/lib/turn'

test('only the repeat turn shows the sentence to copy', () => {
  expect(showsPrompt('repeat_after')).toBe(true)
  // Neither the listening turn nor the answer turn hands over the English.
  expect(showsPrompt('listen_retell')).toBe(false)
  expect(showsPrompt('speak_answer')).toBe(false)
})

test('the verdict distinguishes a caught sentence from a missed one', () => {
  expect(retellVerdict(true)).not.toBe(retellVerdict(false))
})
