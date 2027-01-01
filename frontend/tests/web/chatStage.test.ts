import { mount } from '@vue/test-utils'
import { expect, test } from 'vitest'

import ChatStage from '../../src/components/ChatStage.vue'

const base = {
  phase: 'listening',
  armed: false,
  title: '打招呼与自我介绍',
  goal: '打招呼与自我介绍',
  msLeft: 120_000,
  softMs: 180_000,
  showText: false,
  entries: [{ role: 'ai' as const, text: 'Hey, I am Sam.' }],
  translations: {},
  challenge: [],
  hint: null,
  error: '',
  audioPlaying: false,
  goalProgress: null,
  turnCount: 1,
  mode: 'roleplay',
  extended: false,
  silent: false,
  manualHint: '',
}

test('the proposal strip offers one extension', async () => {
  const wrapper = mount(ChatStage, { props: base })

  expect(wrapper.text()).toContain('再聊 2 分钟')
  await wrapper.find('button.more-time').trigger('click')
  expect(wrapper.emitted('extend')).toHaveLength(1)
})

test('an extended session drops the proposal strip', () => {
  const wrapper = mount(ChatStage, { props: { ...base, extended: true } })

  expect(wrapper.text()).not.toContain('再聊')
})

test('the last minute carries a closing notice', () => {
  const wrapper = mount(ChatStage, { props: { ...base, msLeft: 40_000 } })

  expect(wrapper.text()).toContain('还有不到 1 分钟，说完这句就收尾')
})

test('a silent turn enlarges the button and offers a hint', async () => {
  const wrapper = mount(ChatStage, { props: { ...base, silent: true } })

  expect(wrapper.find('button.main.attention').exists()).toBe(true)
  await wrapper.find('button.ask-hint').trigger('click')
  expect(wrapper.emitted('hint')).toHaveLength(1)
})

test('a take in progress is not silence', () => {
  const wrapper = mount(ChatStage, { props: { ...base, silent: true, armed: true } })

  expect(wrapper.find('button.main.attention').exists()).toBe(false)
  expect(wrapper.find('button.ask-hint').exists()).toBe(false)
})

test('a handed-out line shows above the button', () => {
  const wrapper = mount(ChatStage, { props: { ...base, manualHint: 'I went to the park.' } })

  expect(wrapper.text()).toContain('I went to the park.')
  expect(wrapper.text()).toContain('照着说')
})
