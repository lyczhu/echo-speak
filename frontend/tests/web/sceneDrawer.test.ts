import { flushPromises, mount } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'

import SceneDrawer from '../../src/components/SceneDrawer.vue'

const { get } = vi.hoisted(() => ({ get: vi.fn() }))

vi.mock('../../src/lib/api', () => ({ api: { get } }))

const card = (slug: string, titleZh: string, reasonZh: string) => ({
  slug,
  domain: 'daily',
  titleZh,
  titleEn: slug,
  roleZh: 'A neighbour in the hallway.',
  goalZh: titleZh,
  challengePoints: [],
  reasonZh,
})

const options = {
  defaultSlug: 'daily.greeting',
  pool: [],
  items: [
    card('daily.greeting', '打招呼与自我介绍', '还没练过'),
    card('dev.standup', '昨天做了什么', '15 天没练过'),
  ],
  more: [],
}

async function openDrawer() {
  get.mockResolvedValue(options)
  const wrapper = mount(SceneDrawer, { props: { open: false } })
  await wrapper.setProps({ open: true })
  await flushPromises()
  return wrapper
}

test('one tap on a card starts that scene', async () => {
  const wrapper = await openDrawer()

  const cards = wrapper.findAll('button.scene')
  expect(cards).toHaveLength(2)
  await cards[1].trigger('click')

  expect(wrapper.emitted('start')?.[0]).toEqual(['dev.standup'])
})

test('the drawer shows the reason and a recommended badge on the first card', async () => {
  const wrapper = await openDrawer()

  const cards = wrapper.findAll('button.scene')
  expect(cards[0].text()).toContain('还没练过')
  expect(cards[0].text()).toContain('推荐')
  expect(cards[1].text()).not.toContain('推荐')
})

test('the drawer no longer asks for a second confirmation', async () => {
  const wrapper = await openDrawer()

  const labels = wrapper.findAll('button').map((button) => button.text())
  expect(labels).not.toContain('开始')
  expect(labels).not.toContain('自由对话')
  expect(labels).not.toContain('场景演练')
})
