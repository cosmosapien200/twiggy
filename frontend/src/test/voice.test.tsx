import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { toast } from 'sonner'
import { vi } from 'vitest'
import type { Chat } from '@/api/types'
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
  createBiquadFilter = () => new FakeSound()
  createGain = () => new FakeSound()
  createDynamicsCompressor = () => new FakeSound()
  createDelay = () => new FakeSound()
  createBufferSource = () => new FakeSound()
  connect = (next: FakeSound) => next
  decodeAudioData = async () => ({})
  resume = async () => {}
  close = async () => {}
  start() {}
  stop() { this.onended?.() }
}

beforeEach(() => {
  track.stop.mockClear()
  askForMicrophone.mockReset().mockResolvedValue({ getTracks: () => [track] })
  vi.stubGlobal('MediaRecorder', FakeRecorder)
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: askForMicrophone } })
  vi.stubGlobal('AudioContext', FakeSound)
})
afterEach(() => {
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
