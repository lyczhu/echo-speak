import { expect, test } from 'vitest'

import { LEVEL_DESCRIPTIONS, levelLabel, movedLabel, reasonLabel, type LevelEvent } from '../../src/lib/level'

function event(overrides: Partial<LevelEvent> = {}): LevelEvent {
  return {
    fromLevel: 1,
    toLevel: 2,
    reason: 'auto_up',
    dimension: 'listening',
    ...overrides,
  }
}

test('the movement label names the axis', () => {
  expect(movedLabel(event({ dimension: 'speaking', fromLevel: 2, toLevel: 1 }))).toBe(
    '表达 LV2 → LV1',
  )
  expect(movedLabel(event())).toBe('听力 LV1 → LV2')
})

test('levels display with the LV prefix everywhere', () => {
  expect(levelLabel(1)).toBe('LV1')
  expect(levelLabel(3)).toBe('LV3')
  expect(reasonLabel(event({ reason: 'skipped, default D1', fromLevel: 2, toLevel: 1 }))).toBe(
    '跳过，默认从 LV1 开始',
  )
})

test('the same reason reads differently on each axis', () => {
  expect(reasonLabel(event())).toBe('连续两次复述通过，自动升档')
  expect(reasonLabel(event({ dimension: 'speaking' }))).toBe('连续两次表达稳定，自动升档')
  expect(reasonLabel(event({ reason: 'auto_down' }))).toBe('这次复述没通过，自动降档')
  expect(reasonLabel(event({ reason: 'auto_down', dimension: 'speaking' }))).toBe(
    '重说未采纳、阻塞较多或听力档下调，自动降档',
  )
})

test('manual and self-select reasons keep their labels', () => {
  expect(reasonLabel(event({ reason: 'too_hard', fromLevel: 2, toLevel: 1 }))).toBe(
    '觉得太难，手动降听力档',
  )
  expect(reasonLabel(event({ reason: 'self_select', fromLevel: 2, toLevel: 2 }))).toBe('首次自选')
})

test('the converged reason enum reads by direction and evidence', () => {
  expect(reasonLabel(event({ reason: 'manual', fromLevel: 2, toLevel: 1 }))).toBe(
    '觉得太难，手动降档',
  )
  expect(reasonLabel(event({ reason: 'manual', fromLevel: 1, toLevel: 2 }))).toBe(
    '觉得太简单，手动升档',
  )
  expect(reasonLabel(event({ reason: 'retell_miss', fromLevel: 3, toLevel: 2 }))).toBe(
    '连续两场复述没通过，自动降听力档',
  )
})

test('the level self-reports rise with the CEFR anchors', () => {
  // LV2 anchors B1 (normal-speed familiar topics), LV3 anchors B2 (fluent connected speech).
  expect(LEVEL_DESCRIPTIONS[2].ability).toContain('常速')
  expect(LEVEL_DESCRIPTIONS[3].ability).toContain('流畅')
})
