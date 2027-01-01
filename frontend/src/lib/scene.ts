export type ChallengePoint = { en: string; zh?: string }

export type SceneCard = {
  slug: string
  domain: string
  titleZh: string
  titleEn: string
  roleZh: string
  goalZh: string
  challengePoints: ChallengePoint[]
  reasonZh: string
}

export type SceneOptions = {
  defaultSlug: string | null
  pool: string[]
  items: SceneCard[]
  more: SceneCard[]
}

/** The card the drawer opens on: the server's best scene, or nothing when it has no scenes. */
export function startScene(options: SceneOptions | null): SceneCard | null {
  if (!options) return null
  return options.items[0] ?? options.more[0] ?? null
}
