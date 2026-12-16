import { expect, test } from 'vitest'

import { describeWeak } from '../../src/lib/weak'

test('a phoneme key names the word and which sound it was', () => {
  expect(describeWeak('think#0', 3)).toEqual({ word: 'think', phone: '第 1 个音', count: 3 })
  expect(describeWeak('report#2', 1)).toEqual({ word: 'report', phone: '第 3 个音', count: 1 })
})

test('a key without an index is a whole-word error, not a NaN position', () => {
  expect(describeWeak('schedule', 2)).toEqual({ word: 'schedule', phone: '整词', count: 2 })
})
