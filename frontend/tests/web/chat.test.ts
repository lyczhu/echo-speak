import { expect, test } from 'vitest'

import { isUrgent, phaseAction, remainingLabel } from '../../src/lib/chat'

test('the main button carries the whole turn', () => {
  expect(phaseAction('opening', false)).toEqual({ label: '正在准备…', disabled: true })
  expect(phaseAction('ai_speaking', false)).toEqual({ label: '打断，我来接', disabled: false })
  // The take starts on a tap, so the button is the control in both sub-states of listening.
  expect(phaseAction('listening', false)).toEqual({ label: '点一下，开始说话', disabled: false })
  expect(phaseAction('listening', true)).toEqual({
    label: '在录音，点一下结束',
    disabled: false,
  })
  expect(phaseAction('transcribing', true)).toEqual({ label: '识别中', disabled: true })
  expect(phaseAction('thinking', true)).toEqual({ label: '识别中', disabled: true })
  expect(phaseAction('closing', true)).toEqual({ label: '收尾中…', disabled: true })
  expect(phaseAction('review', true)).toEqual({ label: '本次对话已结束', disabled: true })
})

test('the clock counts down in m:ss', () => {
  expect(remainingLabel(107_000)).toBe('1:47')
  expect(remainingLabel(-4_000)).toBe('0:00')
})

test('the last minute reads as urgency', () => {
  expect(isUrgent(59_000, 180_000)).toBe(true)
  expect(isUrgent(61_000, 180_000)).toBe(false)
  // A five minute talk still warns in its last minute, never earlier than sixty seconds.
  expect(isUrgent(120_000, 300_000)).toBe(false)
})
