import { expect, test } from 'vitest'

import { STEPS, progressOf } from '../../src/lib/steps'

test('the progress counts the two stages the learner walks', () => {
  expect(STEPS.map((step) => step.label)).toEqual(['听懂', '说出口'])
  expect(progressOf('listen_retell')).toEqual({ index: 0, total: 2, label: '听懂' })
  expect(progressOf('speak_answer')).toEqual({ index: 1, total: 2, label: '说出口' })
  // The retake is the uptake of the answer, so it belongs to the answer stage.
  expect(progressOf('repeat_after')).toEqual({ index: 1, total: 2, label: '说出口' })
})

test('a session with nothing to fix shows every step as done', () => {
  expect(progressOf('settle')).toEqual({ index: 2, total: 2, label: '完成' })
})

test('a listening read-aloud stays on the listening stage', () => {
  expect(progressOf('repeat_after', 'listen')).toEqual({ index: 0, total: 2, label: '听懂' })
  expect(progressOf('repeat_after', 'answer')).toEqual({ index: 1, total: 2, label: '说出口' })
})
