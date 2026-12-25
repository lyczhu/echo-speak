import { expect, test } from 'vitest'

import {
  reviewAdvanceBlocked,
  reviewCards,
  spokenExpressions,
  turnMarker,
  type ReviewTurn,
} from '../../src/lib/review'

function turn(overrides: Partial<ReviewTurn> = {}): ReviewTurn {
  return {
    index: 0,
    kind: 'speak_answer',
    transcript: 'I think it is good.',
    targetText: null,
    retellOk: null,
    audioUrl: '/api/audio/take.webm',
    feedback: [],
    ...overrides,
  }
}

test('each feedback item becomes a folded card with the original sentence', () => {
  const cards = reviewCards([
    turn({
      feedback: [
        {
          type: 'chunk',
          severity: 'blocking',
          sayableVersion: 'I think it is fine.',
          advancedVersion: 'I reckon so.',
          reasonZh: '更自然',
        },
        {
          type: 'grammar',
          severity: 'noticeable',
          sayableVersion: 'I think it is good.',
          reasonZh: '保持',
        },
      ],
    }),
  ])
  expect(cards).toHaveLength(2)
  expect(cards[0]).toMatchObject({
    turnIndex: 0,
    said: 'I think it is good.',
    sayable: 'I think it is fine.',
    advanced: 'I reckon so.',
    blocking: true,
  })
  expect(cards[1].blocking).toBe(false)
  expect(cards[1].advanced).toBe('')
})

test('the timeline marks blocking turns and clean turns', () => {
  const blocked = turn({
    feedback: [
      { type: 'grammar', severity: 'blocking', sayableVersion: 'x', reasonZh: 'y' },
    ],
  })
  expect(turnMarker(blocked)).toBe('blocking')
  expect(turnMarker(turn())).toBe('clean')
  expect(
    turnMarker(
      turn({
        feedback: [
          { type: 'grammar', severity: 'noticeable', sayableVersion: 'x', reasonZh: 'y' },
        ],
      }),
    ),
  ).toBe('clean')
})

test('spoken expressions dedupe and drop empty transcripts', () => {
  expect(
    spokenExpressions([
      turn({ transcript: ' I think it is good. ' }),
      turn({ index: 1, transcript: 'I think it is good.' }),
      turn({ index: 2, transcript: '' }),
      turn({ index: 3, transcript: 'Nice to meet you.' }),
    ]),
  ).toEqual(['I think it is good.', 'Nice to meet you.'])
})

test('advancing waits for the schedule move to land', () => {
  // The reviewed sentence stays due until the background analysis moves its schedule; advancing
  // before that would serve the same sentence again.
  expect(reviewAdvanceBlocked({ analyzePending: true }, false)).toBe(true)
  expect(reviewAdvanceBlocked({ analyzePending: false }, false)).toBe(false)
  expect(reviewAdvanceBlocked({ analyzePending: false }, true)).toBe(true)
  expect(reviewAdvanceBlocked(undefined, false)).toBe(true)
})