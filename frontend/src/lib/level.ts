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
  self_select: '首次自选',
  'skipped, default D1': '跳过，默认从 D1 开始',
}

export function movedLabel(event: LevelEvent): string {
  const dimension = event.dimension === 'speaking' ? '表达' : '听力'
  return `${dimension} D${event.fromLevel} → D${event.toLevel}`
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
