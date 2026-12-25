import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { toast } from 'sonner'
import { vi } from 'vitest'
import type { Chat } from '@/api/types'
import { Fillers } from '@/features/genie/fillers'
import type { FromWorker } from '@/features/genie/turn.worker'
import { openApp } from './app'

const LISTEN = 'POST /genie/transcripts'
const SEND = 'POST /genie/chats/c1/messages'
const SPEAK = 'POST /genie/chats/c1/speech'
const chat: Chat = { id: 'c1', is_replying: false, rules: { allergens: [], diet: null }, messages: [] }
const routes = {
  'GET /genie/chat': () => ({ body: chat }),
  [LISTEN]: () => ({ body: { text: 'मुझे 2 dosa चाहिए' } }),
  [SEND]: () => ({ events: [{ type: 'text', text: 'कौन सा dosa?' }, { type: 'done' }] }),
  [SPEAK]: () => ({ body: 'mp3' }),
}

const track = { stop: vi.fn() }
const askForMicrophone = vi.fn()

/** jsdom has no microphone and no sound. */
class FakeRecorder {
  static isTypeSupported = (type: string) => type === 'audio/mp4' // like an iPhone
  state = 'inactive'
  mimeType: string
  ondataavailable?: (event: { data: Blob }) => void
  onstop?: () => void
  constructor(_: unknown, { mimeType }: { mimeType: string }) { this.mimeType = mimeType }
  start() { this.state = 'recording' }
  stop() {
    this.state = 'inactive'
    this.ondataavailable?.({ data: new Blob(['sound']) })
    this.onstop?.()
  }
}

/** Every part of the sound chain. It plays until it is stopped. */
class FakeSound {
  static played: FakeSound[] = []
  buffer?: { name: string }
  onended?: () => void
  value = 0
  frequency = this
  gain = this
  threshold = this
  ratio = this
  attack = this
  release = this
  delayTime = this
  playbackRate = this
  createAnalyser = () => new FakeSound()
  createBiquadFilter = () => new FakeSound()
  createGain = () => new FakeSound()
  createDynamicsCompressor = () => new FakeSound()
  createDelay = () => new FakeSound()
  createBufferSource = () => new FakeSound()
  connect = (next: FakeSound) => next
  /** A clip that isn't in the script answers with its own address, so that names it. */
  decodeAudioData = async (bytes: ArrayBuffer) => ({ name: new TextDecoder().decode(bytes) })
  createMediaStreamSource = () => new FakeSound()
  audioWorklet = { addModule: async () => {} }
  resume = async () => {}
  close = async () => {}
  start() { FakeSound.played.push(this) }
  stopped = false
  stop() { this.stopped = true; this.onended?.() }
}

beforeEach(() => {
  track.stop.mockClear()
  FakeSound.played = []
  askForMicrophone.mockReset().mockResolvedValue({ getTracks: () => [track] })
  vi.stubGlobal('MediaRecorder', FakeRecorder)
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: askForMicrophone } })
  vi.stubGlobal('AudioContext', FakeSound)
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  Reflect.deleteProperty(navigator, 'mediaDevices')
})

async function openPanel(more = {}) {
  const app = openApp('/', { ...routes, ...more })
  await userEvent.click(await screen.findByRole('button', { name: 'Ask Genie' }))
  return { ...app, panel: within(await screen.findByRole('complementary', { name: 'Genie' })) }
}
const button = (name: string) => screen.findByRole('button', { name })

test('what the user says becomes a message, and Genie answers aloud', async () => {
  const { sent, panel } = await openPanel()
  await userEvent.click(await button('Talk to Genie'))
  expect(await panel.findByText('Listening…')).toBeInTheDocument()
  await userEvent.click(await button('Send what I said'))

  expect(await panel.findByText('मुझे 2 dosa चाहिए')).toBeInTheDocument()
  expect(sent(LISTEN)).toEqual([{ file: 'audio/mp4' }])
  expect(sent(SEND)).toEqual([{ text: 'मुझे 2 dosa चाहिए', input_type: 'tap', page: 'home' }])
  expect(track.stop).toHaveBeenCalledOnce() // the browser's "recording" light goes off

  await userEvent.click(await button('Stop speaking'))
  expect(sent(SPEAK)).toHaveLength(1)
  await waitFor(() => expect(screen.queryByRole('button', { name: 'Stop speaking' })).toBeNull())
})

test('a cancelled recording goes nowhere, and closing the panel cancels too', async () => {
  const { sent, panel } = await openPanel()
  await userEvent.click(await button('Talk to Genie'))
  await panel.findByText('Listening…')
  await userEvent.click(await button('Cancel'))
  expect(await screen.findByLabelText('Message Genie')).toBeInTheDocument()

  await userEvent.click(await button('Talk to Genie'))
  await panel.findByText('Listening…')
  await userEvent.click(await button('Close Genie'))
  expect(track.stop).toHaveBeenCalledTimes(2)
  expect(sent(LISTEN)).toEqual([])
  expect(sent(SEND)).toEqual([])
})

test('a typed message is answered in silence', async () => {
  const { sent } = await openPanel()
  await userEvent.type(await screen.findByLabelText('Message Genie'), 'dosa{Enter}')
  expect(await screen.findByText('कौन सा dosa?')).toBeInTheDocument()
  await button('Talk to Genie') // the reply has ended
  expect(sent(SPEAK)).toEqual([])
})

test('without permission, or if nothing was heard, the user can still type', async () => {
  vi.spyOn(toast, 'error')
  askForMicrophone.mockRejectedValueOnce(new DOMException('no', 'NotAllowedError'))
  const { sent } = await openPanel({ [LISTEN]: () => ({ status: 422, body: { detail: "Genie didn't hear anything." } }) })
  await userEvent.click(await button('Talk to Genie'))
  await waitFor(() => expect(toast.error).toHaveBeenLastCalledWith(expect.stringContaining("can't use your microphone")))

  await userEvent.click(await button('Talk to Genie'))
  await userEvent.click(await button('Send what I said'))
  await waitFor(() => expect(toast.error).toHaveBeenLastCalledWith("Genie didn't hear anything."))
  expect(await screen.findByLabelText('Message Genie')).toBeInTheDocument()
  expect(sent(SEND)).toEqual([])
})

test('there is no microphone button where the browser has no microphone', async () => {
  Reflect.deleteProperty(navigator, 'mediaDevices')
  await openPanel()
  expect(await button('Send')).toBeDisabled()
  expect(screen.queryByRole('button', { name: 'Talk to Genie' })).toBeNull()
})

/** What was played, such as "searching-hi" or "reply". */
const heard = () => FakeSound.played.map(({ buffer }) => /(\w+-\w\w)-\d\.mp3/.exec(buffer!.name)?.[1] ?? 'reply')
const finish = (index: number) => act(async () => FakeSound.played[index].onended?.())
const pause = (ms: number) => act(() => new Promise((resolve) => setTimeout(resolve, ms)))
const using = (name: string) => ({ type: 'tool', id: name, name, label: name, state: 'running' })
const speakTo = async (more = {}) => {
  const app = await openPanel(more)
  await userEvent.click(await button('Talk to Genie'))
  await pause(20) // the clips load
  await userEvent.click(await button('Send what I said'))
  return app
}

describe('fillers', () => {
  test.each([
    ['search_restaurants', 'कुछ spicy दिखाओ', 'searching-hi'],
    ['get_menu', 'menu காட்டுங்க', 'searching-ta'],
    ['search_restaurants', 'Something spicy', 'searching-en'],
    ['add_to_cart', '2 dosa चाहिए', 'preparing-hi'],
    ['update_cart_item', '3 ஆக்குங்க', 'preparing-ta'],
    ['preview_order', 'Show me the bill', 'preparing-en'],
  ])('%s, asked with "%s", is %s', async (tool, text, clip) => {
    await speakTo({
      [LISTEN]: () => ({ body: { text } }),
      [SEND]: () => ({ events: [using(tool), using('get_menu')], hang: true }),
    })
    await waitFor(() => expect(heard()).toEqual([clip]))
    await pause(1100)
    expect(heard()).toEqual([clip]) // only one for each message
    await userEvent.click(await button('Stop'))
    await waitFor(() => expect(FakeSound.played[0].stopped).toBe(true))
  })

  test.each([
    ['हाँ', 'thinking-hi'], ['ஆமா', 'thinking-ta'], ['Yes', 'thinking-en'],
  ])('after a second without a step or an answer to "%s", it is %s', async (text, clip) => {
    await speakTo({
      [LISTEN]: () => ({ body: { text } }),
      [SEND]: () => ({ events: [{ type: 'thinking', busy: false }, using('set_budget')], hang: true }),
    })
    await pause(800)
    expect(heard()).toEqual([])
    await pause(300)
    expect(heard()).toEqual([clip])
  })

  test('a quick reply has none', async () => {
    await speakTo()
    await waitFor(() => expect(heard()).toEqual(['reply']))
    await pause(1100)
    expect(heard()).toEqual(['reply'])
  })

  test('a typed message has none, even in the middle of voice', async () => {
    const { sent } = await speakTo()
    await waitFor(() => expect(heard()).toEqual(['reply']))
    await finish(0)
    await userEvent.type(await screen.findByLabelText('Message Genie'), 'dosa{Enter}')
    await waitFor(() => expect(sent(SEND)).toHaveLength(2))
    await pause(1100)
    expect(heard()).toEqual(['reply'])
  })

  test('the reply waits for it to end', async () => {
    const { sent } = await speakTo({
      [SEND]: () => ({ events: [using('search_restaurants'), { type: 'text', text: 'ठीक है' }, { type: 'done' }] }),
    })
    await waitFor(() => expect(sent(SPEAK)).toHaveLength(1))
    await pause(50)
    expect(heard()).toEqual(['searching-hi'])
    await finish(0)
    await waitFor(() => expect(heard()).toEqual(['searching-hi', 'reply']))
  })

  test('closing the panel stops it, and the reply', async () => {
    await speakTo({ [SEND]: () => ({ events: [using('search_restaurants'), { type: 'done' }] }) })
    await waitFor(() => expect(heard()).toEqual(['searching-hi']))
    await userEvent.click(await button('Close Genie'))
    expect(FakeSound.played[0].stopped).toBe(true)
    await pause(50)
    expect(heard()).toHaveLength(1)
  })

  test('the same clip never comes twice in a row', async () => {
    vi.stubGlobal('fetch', async (url: string) => new Response(url))
    const fillers = new Fillers()
    fillers.load(new FakeSound() as unknown as BaseAudioContext)
    await pause(20)
    const names = Array.from({ length: 30 }, () => fillers.pick('thinking', 'ta')!.name)
    expect(new Set(names).size).toBe(3)
    expect(names.some((name, i) => name === names[i - 1])).toBe(false)
  })
})

describe('hands-free', () => {
  /** Stands in for the models. The test says what they heard. */
  class FakeWorker {
    static last: FakeWorker
    static works = true
    told: unknown[] = []
    terminate = vi.fn()
    onmessage?: (event: { data: FromWorker }) => void
    constructor() {
      FakeWorker.last = this
      setTimeout(() => this.onmessage?.({ data: { type: FakeWorker.works ? 'ready' : 'failed' } }))
    }
    postMessage(message: unknown) { this.told.push(message) }
    hear(type: 'start' | 'end') {
      act(() => this.onmessage?.({ data: type === 'end' ? { type, sound: new Float32Array(1600) } : { type } }))
    }
  }
  beforeEach(() => {
    FakeWorker.works = true
    vi.stubGlobal('Worker', FakeWorker)
    vi.stubGlobal('AudioWorkletNode', class extends FakeSound { port = {} })
  })
  const talk = async (more = {}) => {
    const app = await openPanel(more)
    await userEvent.click(await button('Talk to Genie'))
    return app
  }

  test('one tap starts a conversation, and speaking interrupts Genie', async () => {
    const { sent, panel } = await talk()
    await panel.findByText('Listening…')
    const { last: models } = FakeWorker
    models.hear('start')
    expect(await panel.findByText('Go on, I’m listening…')).toBeInTheDocument()
    models.hear('end')
    expect(await panel.findByText('मुझे 2 dosa चाहिए')).toBeInTheDocument()
    expect(sent(LISTEN)).toEqual([{ file: 'audio/wav' }])
    expect(sent(SEND)).toEqual([{ text: 'मुझे 2 dosa चाहिए', input_type: 'hands_free', page: 'home' }])

    expect(await panel.findByText('Talk to interrupt Genie')).toBeInTheDocument()
    expect(sent(SPEAK)).toHaveLength(1)
    expect(models.told).toEqual(expect.arrayContaining(['forget', { hearing: 'guard' }]))
    models.hear('start')
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Stop speaking' })).toBeNull())
    models.hear('end')
    await waitFor(() => expect(sent(SEND)).toHaveLength(2))

    await userEvent.click(await button('End'))
    expect(track.stop).toHaveBeenCalledOnce()
    expect(models.terminate).toHaveBeenCalledOnce()
    expect(await screen.findByLabelText('Message Genie')).toBeInTheDocument()
  })

  test('Genie listens, thinks, approves an order and listens again', async () => {
    const mood = () => document.querySelector<HTMLElement>('[data-mood]')!.dataset.mood
    const order = { type: 'order', order_id: 'o1', restaurant: 'Lotus House', total: 119 }
    let events: unknown[] = [using('place_order')]
    let hang = true
    const { panel } = await talk({ [SEND]: () => ({ events, hang }) })
    await panel.findByText('Listening…')
    expect(mood()).toBe('listens')
    FakeWorker.last.hear('end')
    await panel.findByText('Genie is thinking…')
    expect(mood()).toBe('thinks')
    await userEvent.click(await button('Stop'))

    events = [{ ...using('place_order'), state: 'done' }, order, { type: 'done' }]
    hang = false
    FakeWorker.last.hear('end')
    await waitFor(() => expect(mood()).toBe('approves'))
    await waitFor(() => expect(heard()).toContain('reply'))
    await finish(heard().indexOf('reply'))
    await waitFor(() => expect(mood()).toBe('listens'))
    const card = () => panel.getByRole('region', { name: 'Order from Lotus House' }).querySelector('img[src*=approves]')
    expect(card()).toBeNull() // one Genie at a time
    await userEvent.click(await button('End'))
    expect(card()).not.toBeNull()
  })

  test('only a new order gets a thumbs up, not one that is looked up', async () => {
    const { panel } = await openPanel({
      [SEND]: () => ({ events: [{ ...using('track_order'), state: 'done' }, { type: 'order', order_id: 'o1', restaurant: 'Lotus House', total: 119 }, { type: 'done' }] }),
    })
    await userEvent.type(await screen.findByLabelText('Message Genie'), 'where is it?{Enter}')
    const card = await panel.findByRole('region', { name: 'Order from Lotus House' })
    expect(card.querySelector('img[src*=approves]')).toBeNull()
  })

  describe('the screen', () => {
    const release = vi.fn(async () => {})
    const keepOn = vi.fn()
    beforeEach(() => {
      release.mockClear()
      keepOn.mockReset().mockResolvedValue({ release })
      Object.defineProperty(navigator, 'wakeLock', { configurable: true, value: { request: keepOn } })
    })
    afterEach(() => { Reflect.deleteProperty(navigator, 'wakeLock') })

    test('stays on for the whole conversation, and no longer', async () => {
      const { panel } = await talk()
      await panel.findByText('Listening…')
      FakeWorker.last.hear('end')
      await waitFor(() => expect(heard()).toContain('reply'))
      expect(keepOn).toHaveBeenCalledExactlyOnceWith('screen')
      expect(release).not.toHaveBeenCalled()
      await userEvent.click(await button('End'))
      await waitFor(() => expect(release).toHaveBeenCalledOnce())
    })

    test('may lock if the browser refuses, and the conversation still works', async () => {
      keepOn.mockRejectedValue(new DOMException('low battery', 'NotAllowedError'))
      const { panel } = await talk()
      await panel.findByText('Listening…')
      await userEvent.click(await button('End'))
      expect(await screen.findByLabelText('Message Genie')).toBeInTheDocument()
    })
  })

  test('a noise is ignored, and closing the panel turns the microphone off', async () => {
    vi.spyOn(toast, 'error')
    const { sent, panel } = await talk({ [LISTEN]: () => ({ status: 422, body: { detail: "Genie didn't hear anything." } }) })
    await panel.findByText('Listening…')
    FakeWorker.last.hear('start')
    FakeWorker.last.hear('end')
    await waitFor(() => expect(FakeWorker.last.told).toContain('forget'))
    expect(await panel.findByText('Listening…')).toBeInTheDocument()
    expect(sent(SEND)).toEqual([])
    expect(toast.error).not.toHaveBeenCalled()
    await userEvent.click(await button('Close Genie'))
    expect(track.stop).toHaveBeenCalledOnce()
  })

  test('talking over a filler stops it', async () => {
    const { panel } = await talk({ [SEND]: () => ({ events: [using('search_restaurants'), { type: 'done' }] }) })
    await panel.findByText('Listening…')
    await pause(20)
    FakeWorker.last.hear('end')
    await waitFor(() => expect(heard()).toEqual(['searching-hi']))
    await waitFor(() => expect(FakeWorker.last.told).toContainEqual({ hearing: 'filler' }))
    FakeWorker.last.hear('start')
    expect(FakeSound.played[0].stopped).toBe(true)
    await pause(50)
    expect(heard()).toHaveLength(1)
  })

  test('Genie can end it, once he has said goodbye', async () => {
    const { panel } = await talk({
      [SEND]: () => ({ events: [using('end_conversation'), { type: 'goodbye' }, { type: 'text', text: 'फिर मिलेंगे' }, { type: 'done' }] }),
    })
    await panel.findByText('Listening…')
    FakeWorker.last.hear('end')
    await waitFor(() => expect(heard()).toEqual(['reply']))
    expect(track.stop).not.toHaveBeenCalled()
    await finish(0)
    expect(await screen.findByLabelText('Message Genie')).toBeInTheDocument()
    expect(track.stop).toHaveBeenCalledOnce()
  })

  test('interrupting the goodbye keeps the conversation going', async () => {
    const { panel } = await talk({ [SEND]: () => ({ events: [{ type: 'goodbye' }, { type: 'text', text: 'Bye' }, { type: 'done' }] }) })
    await panel.findByText('Listening…')
    FakeWorker.last.hear('end')
    await waitFor(() => expect(heard()).toEqual(['reply']))
    FakeWorker.last.hear('start')
    await pause(50)
    expect(track.stop).not.toHaveBeenCalled()
    expect(await panel.findByText('Go on, I’m listening…')).toBeInTheDocument()
  })

  test('if the models do not work, a button ends the recording instead', async () => {
    FakeWorker.works = false
    await talk()
    await userEvent.click(await button('Send what I said'))
    expect(await screen.findByText('मुझे 2 dosa चाहिए')).toBeInTheDocument()
  })
})
