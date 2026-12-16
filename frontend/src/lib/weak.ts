export type WeakView = { word: string; phone: string; count: number }

// The stored key is "word#phoneIndex" as written by the assessment adapter; a key without an
// index is a whole-word error, so it must not be shown as "第 NaN 个音".
export function describeWeak(key: string, count: number): WeakView {
  const [word, raw] = key.split('#')
  const index = Number(raw)
  const phone = Number.isInteger(index) ? `第 ${index + 1} 个音` : '整词'
  return { word, phone, count }
}
