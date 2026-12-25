export type LevelDimension = 'listening' | 'speaking'

export type LevelEvent = {
  fromLevel: number
  toLevel: number
  reason: string
  dimension: LevelDimension
}

const REASON: Record<string, string> = {
  too_hard: '觉得太难，手动降听力档',
  too_easy: '觉得太简单，手动升听力档',
  'retell failed': '复述没通过，自动降听力档',
  'in-session': '会话内两次听不懂，自动降听力档',
  retell_miss: '连续两场复述没通过，自动降听力档',
  recalibrate: '重新校准起点',
  self_select: '首次自选',
  'skipped, default D1': '跳过，默认从 LV1 开始',
}

export function levelLabel(n: number): string {
  return `LV${n}`
}

// Two-line self-report per level: where the learner stands and what the level aims at.
export const LEVEL_DESCRIPTIONS: Record<number, { ability: string; goal: string }> = {
  1: {
    ability: '能听懂慢速短句，开口以单词和短句为主，词汇限于常用词',
    goal: '敢开口，完成日常最简单的对话',
  },
  2: {
    ability: '能听懂常速熟悉话题的完整句，能成句回答并说明理由，语法与搭配偶有出错',
    goal: '把话说完整、说准确，能就熟悉话题连续表达',
  },
  3: {
    ability: '能听懂常速连贯语流与复合句，表达流畅、能展开观点，措辞偶尔不够地道',
    goal: '表达更自然得体，能应付工作与复杂话题的讨论',
  },
}

export function movedLabel(event: LevelEvent): string {
  const dimension = event.dimension === 'speaking' ? '表达' : '听力'
  return `${dimension} ${levelLabel(event.fromLevel)} → ${levelLabel(event.toLevel)}`
}

export function reasonLabel(event: LevelEvent): string {
  if (event.reason === 'manual') {
    return event.toLevel < event.fromLevel ? '觉得太难，手动降档' : '觉得太简单，手动升档'
  }
  if (event.dimension === 'speaking') {
    if (event.reason === 'auto_up') return '连续两次表达稳定，自动升档'
    if (event.reason === 'auto_down') return '重说未采纳、阻塞较多或听力档下调，自动降档'
  }
  if (event.reason === 'auto_up') return '连续两次复述通过，自动升档'
  if (event.reason === 'auto_down') return '这次复述没通过，自动降档'
  return REASON[event.reason] ?? event.reason
}
