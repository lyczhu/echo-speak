import { expect, test } from 'vitest'

import {
  goalLabel,
  isUrgent,
  noticeLabel,
  phaseAction,
  readShowText,
  remainingLabel,
  saveShowText,
  shouldPropose,
  silenceStage,
} from '../../src/lib/chat'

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

test('goal progress shows as n/N and stays out of a free chat', () => {
  expect(goalLabel({ done: 1, total: 3 })).toBe('目标 1/3')
  expect(goalLabel({ done: 0, total: 0 })).toBe('')
  expect(goalLabel(null)).toBe('')
})

test('the proposal follows the soft limit and the free round cap', () => {
  expect(shouldPropose(120_000, 180_000, 1, 'roleplay', false)).toBe(true)
  expect(shouldPropose(200_000, 180_000, 1, 'roleplay', false)).toBe(false)
  // Free chat proposes on eight rounds even with time left on the clock.
  expect(shouldPropose(320_000, 300_000, 8, 'free', false)).toBe(true)
  expect(shouldPropose(320_000, 300_000, 7, 'free', false)).toBe(false)
  // Free chat's soft limit is its stop, so time alone never proposes there.
  expect(shouldPropose(120_000, 300_000, 3, 'free', false)).toBe(false)
  // A session that already extended is never asked again.
  expect(shouldPropose(10_000, 180_000, 9, 'roleplay', true)).toBe(false)
})

test('the last minute warns before the hard stop', () => {
  expect(noticeLabel(50_000)).toBe('还有不到 1 分钟，说完这句就收尾')
  expect(noticeLabel(90_000)).toBe('')
  expect(noticeLabel(0)).toBe('')
})

test('silence escalates at five and ten seconds', () => {
  expect(silenceStage(0)).toBe(0)
  expect(silenceStage(4_999)).toBe(0)
  expect(silenceStage(5_000)).toBe(1)
  expect(silenceStage(10_000)).toBe(2)
})

test('the text switch survives a reload and a broken storage', () => {
  saveShowText(true)
  expect(readShowText()).toBe(true)
  saveShowText(false)
  expect(readShowText()).toBe(false)

  const original = globalThis.localStorage
  // A private-mode browser throws on access; the switch must still work for this page.
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    get() {
      throw new Error('denied')
    },
  })
  expect(readShowText()).toBe(false)
  expect(() => saveShowText(true)).not.toThrow()
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: original })
})
