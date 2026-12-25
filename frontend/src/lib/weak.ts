export type WeakView = { word: string; phone: string; count: number; speakable: boolean }

// The stored key is "word#phoneIndex" for phonemes, a normalized sentence for a missing chunk
// or a missed retell, and a fixed enum for grammar; each kind needs its own label and audio.
export function describeWeak(
  kind: string,
  key: string,
  count: number,
  text?: string | null,
): WeakView {
  if (kind === 'missing_chunk') {
    return { word: text || key, phone: '缺语块', count, speakable: true }
  }
  if (kind === 'fluency') {
    return { word: text || key, phone: '复述没抓住', count, speakable: true }
  }
  if (kind === 'grammar_pattern') {
    return { word: key, phone: '语法模式', count, speakable: false }
  }
  const [word, raw] = key.split('#')
  const index = Number(raw)
  const phone = Number.isInteger(index) ? `第 ${index + 1} 个音` : '整词'
  return { word, phone, count, speakable: true }
}
