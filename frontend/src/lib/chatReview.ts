export type ReviewItem = {
  span: string
  sayable: string
  advanced?: string
  reasonZh: string
  severity?: string
  turnIdx?: number
  done: boolean
}

export type GoalPoint = { en: string; zh?: string; done: boolean }

export type ReviewStats = { turns: number; spokenSec: number; wordsPerTurn: number }

export type ReviewPayload = {
  reviewStatus: string
  review: {
    items?: ReviewItem[]
    stats?: ReviewStats
    goal?: { done?: number; total?: number; points?: GoalPoint[] }
    timeline?: TimelineDot[]
    said?: string[]
    chunks?: string[]
  } | null
}

export type TimelineDot = { idx: number; blocking: boolean; goal: boolean }

/** The report opens the first card: one open card gives the page a focus without hiding the rest. */
export function firstOpenIndex(): number {
  return 0
}

/** A timeline dot can only jump when the turn it marks actually produced a card. */
export function cardForTurn(items: ReviewItem[], idx: number): number {
  return items.findIndex((item) => item.turnIdx === idx)
}
