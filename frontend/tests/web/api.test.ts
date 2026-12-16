import { expect, test } from 'vitest'

import { errorMessage } from '../../src/lib/api'

test('a FastAPI error shows its detail instead of the JSON envelope', () => {
  expect(errorMessage('{"detail":"没有录到声音，请再说一次"}', 'Bad Request')).toBe(
    '没有录到声音，请再说一次',
  )
})

test('an error that is not JSON is shown as it came', () => {
  expect(errorMessage('upstream unavailable', 'Bad Gateway')).toBe('upstream unavailable')
})

test('an empty body falls back to the status text', () => {
  expect(errorMessage('', 'Bad Request')).toBe('Bad Request')
})

test('a JSON body without detail is still readable', () => {
  expect(errorMessage('{"items":[]}', 'Bad Request')).toBe('{"items":[]}')
})
