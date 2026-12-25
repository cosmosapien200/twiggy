import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { useLocation } from 'react-router'
import { toast } from 'sonner'
import { ApiError, messageOf, request, stream } from '@/api/client'
import { chatQuery, orderQuery, ordersQuery, queryClient, refreshCarts } from '@/api/queries'
import type { Chat, ChatItem, MessageInput, Order, StreamEvent } from '@/api/types'
import { useWide } from '@/lib/use-wide'
import { addEvent, describePage, endTools, newMessage } from './chat'
import { GenieContext, type Genie, type GenieTab } from './genie-context'
import { useConversation } from './use-conversation'
import { useSpeaker } from './use-speaker'

const { queryKey } = chatQuery
const STOPPING_TRIES = 6
const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

function updateChat(change: (chat: Chat) => Chat) {
  queryClient.setQueryData(queryKey, (chat) => chat && change(chat))
}

function updateItems(messageId: string, change: (items: ChatItem[]) => ChatItem[]) {
  updateChat((chat) => ({
    ...chat,
    messages: chat.messages.map((message) =>
      message.id === messageId ? { ...message, items: change(message.items) } : message),
  }))
}

/** Lives outside the pages, so a reply carries on while the user looks around. */
export function GenieProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false)
  const [tab, setTab] = useState<GenieTab>('chat')
  const [replying, setReplying] = useState(false)
  const [thinking, setThinking] = useState(false)
  const [busy, setBusy] = useState(false)
  const wide = useWide()
  const { pathname } = useLocation()
  const latest = useRef({ pathname, wide, conversing: false, endConversation: () => {} })
  const leaving = useRef(false) // Genie is saying goodbye
  const reply = useRef<AbortController | null>(null)
  useEffect(() => () => reply.current?.abort(), [])
  const { speaking, filling, speak, hush, unlock, fillSilence, step, loudness: voiceLoudness } = useSpeaker()

  const handle = useCallback((messageId: string, event: StreamEvent) => {
    updateItems(messageId, (items) => addEvent(items, event))
    setThinking(event.type !== 'text') // also during a step, or Genie would flicker in and out
    setBusy(event.type === 'thinking' && event.busy)
    if (event.type === 'tool' && event.state === 'running' && event.name) step(event.name)
    if (event.type === 'goodbye') leaving.current = true
    if (event.type === 'cart') void refreshCarts().catch(() => {})
    if (event.type === 'order') {
      void queryClient.invalidateQueries({ queryKey: ordersQuery.queryKey })
      void queryClient.invalidateQueries({ queryKey: orderQuery(event.order_id).queryKey })
    }
    if (event.type === 'rule') {
      updateChat((chat) => ({
        ...chat,
        rules: {
          allergens: [...new Set([...chat.rules.allergens, ...event.allergens])],
          diet: event.diet ?? chat.rules.diet,
        },
      }))
    }
  }, [step])

  const send = useCallback(async (text: string, how: MessageInput['input_type'] = 'typed') => {
    if (reply.current) return
    hush()
    const controller = new AbortController()
    const { signal } = controller
    reply.current = controller
    leaving.current = false
    if (how !== 'typed') fillSilence(text, { microphone: latest.current.conversing })
    setReplying(true)
    setThinking(true)
    const message = newMessage(text, how)
    try {
      const chat = (await queryClient.fetchQuery(chatQuery)) ?? (await request<Chat>('POST', '/genie/chats', { signal }))
      signal.throwIfAborted()
      queryClient.setQueryData(queryKey, { ...chat, messages: [...chat.messages, message] })
      const body: MessageInput = { text, input_type: how, ...describePage(latest.current.pathname) }
      let finished = false
      for (let tries = 1; !finished; tries++) {
        try {
          for await (const event of stream<StreamEvent>('POST', `/genie/chats/${chat.id}/messages`, { body, signal })) {
            handle(message.id, event)
            finished = event.type === 'done'
          }
          if (!finished) throw new ApiError(0, null) // the connection dropped
        } catch (error) {
          // Just after "Stop", the server may still be finishing the last reply.
          const busy = error instanceof ApiError && error.status === 409
          if (!busy || tries >= STOPPING_TRIES || signal.aborted) throw error
          await wait(500)
        }
      }
      const { conversing } = latest.current
      if (how === 'tap' || (how === 'hands_free' && conversing)) {
        void speak(chat.id, { microphone: conversing }).then((finished) => {
          if (finished && leaving.current) latest.current.endConversation()
        })
      }
    } catch (error) {
      hush()
      updateItems(message.id, (items) => [
        ...endTools(items),
        signal.aborted ? { type: 'stopped' } : { type: 'error', message: messageOf(error) },
      ])
      if (!signal.aborted && !queryClient.getQueryData(queryKey)) toast.error(messageOf(error))
      void refreshCarts().catch(() => {}) // something may have changed before it broke
    } finally {
      reply.current = null
      setReplying(false)
      setThinking(false)
      setBusy(false)
    }
  }, [handle, hush, speak, fillSilence])

  const {
    state: conversation, start: startConversation, end: endConversation, loudness: microphoneLoudness,
  } = useConversation({
    // Deaf while he thinks: a yes said now would be for a bill that the user hasn't seen.
    hearing: replying ? 'deaf' : filling ? 'filler' : speaking ? 'guard' : 'listen',
    onStart: hush,
    onHeard: (text) => void send(text, 'hands_free'),
  })
  useEffect(() => { latest.current = { pathname, wide, conversing: conversation !== 'off', endConversation } })

  // What the microphone hears while he thinks doesn't count, so nothing should move with it.
  const userTurn = !replying && !speaking
  const loudness = useCallback(
    () => Math.max(voiceLoudness(), userTurn ? microphoneLoudness() : 0),
    [voiceLoudness, microphoneLoudness, userTurn],
  )

  const actions = useMemo(() => ({
    show: (message?: string) => {
      setOpen(true)
      if (message) {
        setTab('chat')
        void send(message)
      }
    },
    hide: () => { endConversation(); hush(); setOpen(false) },
    leave: () => {
      if (latest.current.wide) return
      endConversation() // the microphone is never on without showing it
      setOpen(false)
    },
    setTab,
    send: (text: string, how?: MessageInput['input_type']) => void send(text, how),
    stop: () => { hush(); reply.current?.abort() },
    startConversation,
    endConversation: () => { endConversation(); hush() },
    unlockVoice: unlock,
    hush,
    startNewChat: async () => {
      reply.current?.abort()
      hush()
      try {
        queryClient.setQueryData(queryKey, await request<Chat>('POST', '/genie/chats'))
      } catch (error) {
        toast.error(messageOf(error))
      }
    },
    placeOrder: async (confirmationId: string) => {
      const chat = queryClient.getQueryData(queryKey)
      if (!chat) return
      hush()
      try {
        const order = await request<Order>('POST', `/genie/chats/${chat.id}/orders`, {
          body: { confirmation_id: confirmationId },
        })
        queryClient.setQueryData(orderQuery(order.id).queryKey, order)
        const item: ChatItem = {
          type: 'order', order_id: order.id, restaurant: order.restaurant, total: order.bill.total,
        }
        updateChat((now) => ({ ...now, messages: [...now.messages, newMessage('Place order', 'button', [item])] }))
        void queryClient.invalidateQueries({ queryKey: ordersQuery.queryKey })
      } catch (error) {
        // Trying again is safe: the server never orders the same bill twice.
        const unsure = error instanceof ApiError && error.isUncertain
        toast.error(unsure ? `${messageOf(error)} If it went through, it is in your orders.` : messageOf(error))
      }
      void refreshCarts().catch(() => {})
    },
  }), [send, unlock, hush, startConversation, endConversation])

  const genie = useMemo<Genie>(
    () => ({ open, tab, replying, thinking, busy, speaking, conversation, loudness, ...actions }),
    [open, tab, replying, thinking, busy, speaking, conversation, loudness, actions],
  )
  return <GenieContext value={genie}>{children}</GenieContext>
}
