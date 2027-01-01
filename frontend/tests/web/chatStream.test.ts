import { expect, test } from 'vitest'

import { newUtteranceId, sseEvents } from '../../src/lib/chatStream'

function streamOf(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder()
  return new ReadableStream({
    start(controller) {
      chunks.forEach((chunk) => controller.enqueue(encoder.encode(chunk)))
      controller.close()
    },
  })
}

async function collect(reader: ReadableStream<Uint8Array>) {
  const out: { event: string; data: unknown }[] = []
  for await (const item of sseEvents(reader.getReader())) out.push(item)
  return out
}

test('parses frames split across network chunks', async () => {
  const got = await collect(
    streamOf([
      'event: asr\ndata: {"text":"I am go","confid',
      'ence":0.72}\n\nevent: reply\ndata: {"text":"Where?"}\n\n',
    ]),
  )
  expect(got).toEqual([
    { event: 'asr', data: { text: 'I am go', confidence: 0.72 } },
    { event: 'reply', data: { text: 'Where?' } },
  ])
})

test('keeps Chinese text intact in the payload', async () => {
  const got = await collect(streamOf(['event: hint\ndata: {"reasonZh":"时态不一致"}\n\n']))
  expect(got[0].data).toEqual({ reasonZh: '时态不一致' })
})

test('ignores comments and heartbeat lines', async () => {
  const got = await collect(
    streamOf([': keep-alive\n\nevent: turn_end\ndata: {"turnId":"a1"}\n\n']),
  )
  expect(got).toEqual([{ event: 'turn_end', data: { turnId: 'a1' } }])
})

test('drops a frame whose payload will not parse', async () => {
  const got = await collect(streamOf(['event: reply\ndata: {oops\n\n']))
  expect(got).toEqual([])
})

test('utterance ids are unique per call', () => {
  expect(newUtteranceId()).not.toBe(newUtteranceId())
})
