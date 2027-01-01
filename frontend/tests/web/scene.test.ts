import { expect, test } from 'vitest'

import { startScene, type SceneOptions } from '../../src/lib/scene'

const card = (slug: string) => ({
  slug,
  domain: 'daily',
  titleZh: slug,
  titleEn: slug,
  roleZh: '邻居',
  goalZh: '打招呼',
  challengePoints: [{ en: 'say hello', zh: '打招呼' }],
  reasonZh: '还没练过',
})

const options: SceneOptions = {
  defaultSlug: 'daily.greeting',
  pool: ['daily.greeting'],
  items: [card('daily.greeting'), card('dev.standup')],
  more: [card('job.self_intro')],
}

test('the drawer opens on the first pooled card', () => {
  expect(startScene(options)?.slug).toBe('daily.greeting')
})

test('an empty drawer has nothing to start', () => {
  expect(startScene(null)).toBeNull()
  expect(startScene({ defaultSlug: null, pool: [], items: [], more: [] })).toBeNull()
})
