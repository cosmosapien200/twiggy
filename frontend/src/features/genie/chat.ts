import type { ChatItem, ChatMessage, MessageInput, StreamEvent } from '@/api/types'

/** Add what Genie just did to its reply. The server saves a reply in the same way. */
export function addEvent(items: ChatItem[], event: StreamEvent): ChatItem[] {
  switch (event.type) {
    case 'thinking':
    case 'cart':
    case 'goodbye':
    case 'done':
      return items
    case 'text': {
      const last = items.at(-1)
      return last?.type === 'text'
        ? [...items.slice(0, -1), { ...last, text: last.text + event.text }]
        : [...items, event]
    }
    case 'tool': {
      const started = items.findIndex((item) => item.type === 'tool' && item.id === event.id)
      return started < 0 ? [...items, event] : items.with(started, event)
    }
    default:
      return [...items, event]
  }
}

/** A reply that ended early must not look as if a tool is still running. */
export const endTools = (items: ChatItem[]) =>
  items.filter((item) => item.type !== 'tool' || item.state !== 'running')

/** Whether this message placed an order, and didn't only look at one. */
export const hasOrdered = ({ input_type, items }: ChatMessage) =>
  items.some((item) => item.type === 'order')
  && (input_type === 'button' || items.some((item) => item.type === 'tool' && item.name === 'place_order' && item.state === 'done'))

/** Sent since the page was opened, so it may move. Older ones are simply there. */
export const isNew = ({ id }: ChatMessage) => id.startsWith('new-')

let count = 0

/** The id only lives on this page. crypto.randomUUID would need HTTPS, which a phone on the same Wi-Fi doesn't have. */
export const newMessage = (
  text: string,
  input_type: ChatMessage['input_type'],
  items: ChatItem[] = [],
): ChatMessage => ({
  id: `new-${++count}`, text, input_type, items, created_at: new Date().toISOString(),
})

/** What Genie is told about the page the user has open. */
export function describePage(pathname: string): Pick<MessageInput, 'page' | 'restaurant_id'> {
  const [, first, second] = pathname.split('/')
  switch (first) {
    case '': return { page: 'home' }
    case 'search': return { page: 'search' }
    case 'restaurants': return { page: 'restaurant', restaurant_id: second }
    case 'cart':
    case 'checkout': return { page: 'checkout' }
    case 'orders': return { page: 'orders' }
    case 'profile': return { page: 'profile' }
    default: return {}
  }
}

const IDEAS: [until: number, ideas: string[]][] = [
  [11, ['Idli or dosa for breakfast', 'Something light under ₹200', 'Order my usual']],
  [16, ['A filling lunch under ₹300', 'Spicy noodles, quickly', 'Order my usual']],
  [19, ['Pani puri or chaat nearby', 'Something sweet', 'Order my usual']],
  [24, ['Something spicy under ₹300', 'Paneer for dinner', 'Order my usual']],
]
export const ideasAt = (hour: number) => IDEAS.find(([until]) => hour < until)![1]
