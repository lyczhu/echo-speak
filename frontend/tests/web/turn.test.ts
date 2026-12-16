import { expect, test } from 'vitest'

import { retellVerdict } from '../../src/lib/turn'

test('the verdict distinguishes a caught sentence from a missed one', () => {
  expect(retellVerdict(true)).not.toBe(retellVerdict(false))
})
