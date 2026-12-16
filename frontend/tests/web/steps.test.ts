import { expect, test } from 'vitest'

import { STEPS, progressOf } from '../../src/lib/steps'

test('the progress counts the three turns the learner walks', () => {
  expect(STEPS.map((step) => step.label)).toEqual(['听懂', '说出口', '重说'])
  expect(progressOf('listen_retell')).toEqual({ index: 0, total: 3, label: '听懂' })
  expect(progressOf('speak_answer')).toEqual({ index: 1, total: 3, label: '说出口' })
  expect(progressOf('repeat_after')).toEqual({ index: 2, total: 3, label: '重说' })
})

test('a session with nothing to fix shows every step as done', () => {
  expect(progressOf('settle')).toEqual({ index: 3, total: 3, label: '完成' })
})
