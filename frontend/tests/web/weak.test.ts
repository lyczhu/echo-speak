import { expect, test } from 'vitest'

import { describeWeak } from '../../src/lib/weak'

test('a phoneme key names the word and which sound it was', () => {
  expect(describeWeak('phoneme', 'think#0', 3)).toEqual({
    word: 'think',
    phone: '第 1 个音',
    count: 3,
    speakable: true,
  })
  expect(describeWeak('phoneme', 'report#2', 1)).toEqual({
    word: 'report',
    phone: '第 3 个音',
    count: 1,
    speakable: true,
  })
})

test('a key without an index is a whole-word error, not a NaN position', () => {
  expect(describeWeak('phoneme', 'schedule', 2)).toEqual({
    word: 'schedule',
    phone: '整词',
    count: 2,
    speakable: true,
  })
})

test('a missing chunk is a phrase that can be played back', () => {
  expect(describeWeak('missing_chunk', 'i think it is fine', 2)).toEqual({
    word: 'i think it is fine',
    phone: '缺语块',
    count: 2,
    speakable: true,
  })
})

test('a fluency weakness names the missed sentence and can be played back', () => {
  expect(describeWeak('fluency', 'is it your phone again', 3)).toEqual({
    word: 'is it your phone again',
    phone: '复述没抓住',
    count: 3,
    speakable: true,
  })
})

test('a sentence weakness displays the readable original when provided', () => {
  expect(
    describeWeak('fluency', 'is it your phone again', 2, 'Is it your phone again?'),
  ).toEqual({
    word: 'Is it your phone again?',
    phone: '复述没抓住',
    count: 2,
    speakable: true,
  })
  expect(
    describeWeak('missing_chunk', 'i think it is fine', 1, 'I think it is fine.').word,
  ).toBe('I think it is fine.')
})
