import { createContext, use } from 'react'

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
  send(text: string): void
  stop(): void
  startNewChat(): Promise<void>
  /** Order a bill from this chat. Only ever called when the user presses the button. */
  placeOrder(confirmationId: string): Promise<void>
}

export const GenieContext = createContext<Genie | null>(null)

export function useGenie() {
  const genie = use(GenieContext)
  if (!genie) throw new Error('useGenie needs a GenieProvider')
  return genie
}
