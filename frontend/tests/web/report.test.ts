import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { expect, test, vi } from 'vitest'

import ChatReport from '../../src/pages/ChatReport.vue'

const { get } = vi.hoisted(() => ({ get: vi.fn() }))

vi.mock('vue-router', () => ({ useRoute: () => ({ params: { sessionId: 'c1' } }) }))
vi.mock('../../src/lib/api', () => ({ api: { get, postForm: vi.fn() } }))

// SubPage brings a router-backed back button, which is not what these assertions are about.
const SlotStub = defineComponent({
  setup(_props, { slots }) {
    return () => h('div', slots.default?.())
  },
})

function mountReport(payload: unknown) {
  get.mockResolvedValue(payload)
  return mount(ChatReport, {
    global: { stubs: { SubPage: SlotStub, AudioButton: true } },
  })
}

const readyWithItem = {
  reviewStatus: 'ready',
  review: {
    items: [
      {
        span: 'What do you want to eat.',
        sayable: 'What do you want to eat?',
        reasonZh: '问句要用问号',
        done: false,
      },
    ],
    stats: { turns: 3, spokenSec: 20, wordsPerTurn: 7.7 },
    goal: { done: 1, total: 2, points: [{ en: 'your weekend plan', zh: '说周末安排', done: true }] },
  },
}

test('a pending analysis shows no sentence block and no verdict', async () => {
  const wrapper = mountReport({ reviewStatus: 'pending', review: null })
  await flushPromises()

  expect(wrapper.text()).toContain('分析中…')
  expect(wrapper.text()).not.toContain('表达建议')
  expect(wrapper.text()).not.toContain('这次没有需要纠正的句子')

  wrapper.unmount()
})

test('a failed analysis reports the failure instead of an empty list', async () => {
  const wrapper = mountReport({ reviewStatus: 'failed', review: null })
  await flushPromises()

  expect(wrapper.text()).toContain('分析未完成')
  expect(wrapper.text()).not.toContain('表达建议')
  expect(wrapper.text()).not.toContain('这次没有需要纠正的句子')
})

test('a finished analysis lists the sentences worth saying again', async () => {
  const wrapper = mountReport(readyWithItem)
  await flushPromises()

  expect(wrapper.text()).not.toContain('分析中…')
  expect(wrapper.text()).toContain('表达建议')
  expect(wrapper.text()).toContain('What do you want to eat?')
  expect(wrapper.text()).toContain('问句要用问号')
  expect(wrapper.text()).toContain('目标 1/2')
  expect(wrapper.text()).not.toContain('这次没有需要纠正的句子')
})

test('a finished analysis with nothing to fix says so', async () => {
  const wrapper = mountReport({
    reviewStatus: 'ready',
    review: { items: [], stats: { turns: 1, spokenSec: 4, wordsPerTurn: 5 }, goal: { done: 0, total: 0 } },
  })
  await flushPromises()

  expect(wrapper.text()).toContain('表达建议')
  expect(wrapper.text()).toContain('这次没有需要纠正的句子。')
})

const twoItems = {
  reviewStatus: 'ready',
  review: {
    items: [
      {
        span: 'What do you want to eat.',
        sayable: 'What do you want to eat?',
        advanced: 'What would you like to eat?',
        reasonZh: '问句要用问号',
        turnIdx: 1,
        done: false,
      },
      {
        span: 'Where can we go.',
        sayable: 'Where can we go?',
        advanced: '',
        reasonZh: '少用 please',
        turnIdx: 3,
        done: false,
      },
    ],
    timeline: [
      { idx: 1, blocking: true, goal: true },
      { idx: 3, blocking: false, goal: false },
    ],
    said: ['I went to the park.'],
    chunks: ['What do you want to eat?'],
    stats: { turns: 2, spokenSec: 9, wordsPerTurn: 5 },
    goal: { done: 1, total: 2, points: [] },
  },
}

test('the first card opens and the rest wait folded', async () => {
  const wrapper = mountReport(twoItems)
  await flushPromises()

  expect(wrapper.text()).toContain('What would you like to eat?')
  expect(wrapper.text()).not.toContain('少用 please')

  await wrapper.findAll('button.card-head')[1].trigger('click')

  expect(wrapper.text()).toContain('少用 please')
  expect(wrapper.text()).not.toContain('What would you like to eat?')
})

test('the timeline marks the turns and opens the card it points at', async () => {
  const wrapper = mountReport(twoItems)
  await flushPromises()

  const dots = wrapper.findAll('button.dot')
  expect(dots).toHaveLength(2)
  expect(dots[0].classes()).toContain('blocking')
  expect(dots[0].classes()).toContain('goal')
  expect(dots[0].attributes('disabled')).toBeUndefined()

  await dots[1].trigger('click')

  expect(wrapper.find('li.card.open').text()).toContain('少用 please')
})

test('said expressions and mastered chunks render as chips', async () => {
  const wrapper = mountReport(twoItems)
  await flushPromises()

  expect(wrapper.text()).toContain('说过的表达')
  expect(wrapper.text()).toContain('I went to the park.')
  expect(wrapper.text()).toContain('已沉淀语块')
  expect(wrapper.findAll('audio-button-stub').length).toBeGreaterThan(0)
})
