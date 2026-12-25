import { createContext, use } from 'react'
import type { MessageInput } from '@/api/types'
import type { Conversation } from './use-conversation'

export type GenieTab = 'chat' | 'order'

export interface Genie {
  open: boolean
  tab: GenieTab
  /** Open the panel, and send a message if there is one. */
  show(message?: string): void
  hide(): void
  /** After following a link in the panel. On a phone the panel would cover the page. */
  leave(): void
  setTab(tab: GenieTab): void

  replying: boolean
  /** The model is busy, and nothing on screen says so yet. */
  thinking: boolean
  /** Too many people are chatting, so the model is waiting for its turn. */
  busy: boolean
  /** Genie answers aloud if the message was spoken, which is "tap" or "hands_free". */
  send(text: string, how?: MessageInput['input_type']): void
  stop(): void
  startNewChat(): Promise<void>
  /** The microphone stays on, and Genie notices by himself when the user has finished. */
  conversation: Conversation
  /** Call this during a tap. Throws if the microphone or this browser can't be used. */
  startConversation(): Promise<void>
  endConversation(): void
  speaking: boolean
  /** How loud the user or Genie is right now, from 0 to 1. For animations, so it isn't state. */
  loudness(): number
  /** Call this during a tap, before Genie has something to say. */
  unlockVoice(): void
  /** Stop Genie's voice. */
  hush(): void
  /** Order a bill from this chat. Only ever called when the user presses the button. */
  placeOrder(confirmationId: string): Promise<void>
}

export const GenieContext = createContext<Genie | null>(null)

export function useGenie() {
  const genie = use(GenieContext)
  if (!genie) throw new Error('useGenie needs a GenieProvider')
  return genie
}
