import { expect, test } from 'vitest'

import RecordButton from '../../src/components/RecordButton.vue'

// Only proves the single-file component compiles: the recording flow itself needs a real
// MediaRecorder, which jsdom does not provide.
test('the record button component compiles', () => {
  expect(RecordButton).toBeTruthy()
})
