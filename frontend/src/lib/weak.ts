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

export type WeakEntry = WeakView & { key: string; kind: string }
export type WeakGroup = { title: string; items: WeakEntry[] }

// Pronunciation items name a word and a sound; sentence items (missed retell or chunk) name a
// whole sentence. That visible difference is the useful split — the backend source of a sentence
// item is not distinguishable on screen, so fluency and missing_chunk share one group.
export function groupWeak(items: WeakEntry[]): WeakGroup[] {
  const groups: WeakGroup[] = []
  const pronunciation = items.filter((item) => item.kind === 'phoneme')
  const sentence = items.filter((item) => item.kind !== 'phoneme')
  if (pronunciation.length) groups.push({ title: '发音弱项', items: pronunciation })
  if (sentence.length) groups.push({ title: '句子弱项', items: sentence })
  return groups
}
