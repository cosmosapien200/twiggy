import { useQuery } from '@tanstack/react-query'
import { cn } from 'cn'
import { Check, LoaderCircle, X } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { chatQuery } from '@/api/queries'
import type { Chat, ChatItem, ChatMessage } from '@/api/types'
import happy from '@/assets/genie-happy.webp'
import { ErrorState, Notice } from '@/components/states'
import { Button } from '@/components/ui/button'
import { BillCard, OptionsCard, OrderCard, QuestionCard, RuleCard } from './cards'
import { ideasAt, isNew } from './chat'
import { useGenie } from './genie-context'
import { MovingGenie } from './moving-genie'

const NEAR_END = 120 // pixels

export function Messages() {
  const { data: chat, error, isPending, refetch } = useQuery(chatQuery)
  const { replying, thinking, busy, conversation } = useGenie()
  const list = useRef<HTMLDivElement>(null)
  const following = useRef(true)
  const last = useRef({ top: 0, size: '' })
  const messages = chat?.messages ?? []

  // Follow the reply, unless the user has scrolled up to read something.
  const content = useRef<HTMLDivElement>(null)
  const follow = () => {
    const box = list.current
    if (box && following.current) box.scrollTop = box.scrollHeight
  }
  useEffect(() => {
    following.current = true // for a new message, wherever they were
    follow()
  }, [messages.length])
  useEffect(() => {
    // Watching the size also covers cards that grow later, when their order loads.
    const observer = new ResizeObserver(follow)
    observer.observe(content.current!)
    observer.observe(list.current!) // it shrinks when the message box grows
    return () => observer.disconnect()
  }, [])

  return (
    <div
      ref={list}
      onScroll={({ currentTarget: box }) => {
        // The reply can also grow past the end by itself, so only going up means "let me read".
        // Turning a phone moves it too, but then the sizes have changed.
        const size = `${box.clientWidth} ${box.clientHeight}`
        const wentUp = box.scrollTop < last.current.top && size === last.current.size
        const nearEnd = box.scrollHeight - box.scrollTop - box.clientHeight < NEAR_END
        following.current = nearEnd || (following.current && !wentUp)
        last.current = { top: box.scrollTop, size }
      }}
      className="min-h-0 flex-1 overflow-y-auto overscroll-contain [overflow-anchor:none]"
    >
      <div ref={content} className="px-4 py-4">
      {messages.length === 0 && !replying && (
        isPending ? <LoaderCircle className="mx-auto mt-10 animate-spin" role="status" aria-label="Loading your chat" />
        : error ? <ErrorState error={error} onRetry={() => void refetch()} />
        : <Welcome />
      )}
      <div role="log" aria-label="Chat with Genie" aria-busy={replying} className="space-y-5">
        {chat && messages.map((message, index) => (
          <Exchange key={message.id} chat={chat} message={message} isLast={index === messages.length - 1} />
        ))}
      </div>
      {/* In a spoken conversation, he thinks beside the microphone instead. */}
      {(thinking || chat?.is_replying) && conversation === 'off' && (
        <p role="status" className="mt-3 flex items-center gap-2 text-muted-foreground">
          <MovingGenie art="thinks" className="h-20 w-auto" />
          {busy ? 'Lots of orders right now, one moment…' : 'Thinking…'}
        </p>
      )}
      </div>
    </div>
  )
}

function Welcome() {
  const { send } = useGenie()
  return (
    <div className="pt-4 text-center">
      <img src={happy} alt="" width={480} height={436} className="mx-auto h-40 w-auto" />
      <h3 className="mt-3 text-2xl font-wide">Your wish, delivered</h3>
      <p className="mx-auto mt-1 max-w-[30ch] text-balance">Tell me what you feel like. I'll find it, check it's safe for you, and show the bill before ordering.</p>
      <ul className="mt-5 flex flex-col items-center gap-2">
        {ideasAt(new Date().getHours()).map((idea) => (
          <li key={idea}>
            <Button variant="outline" className="h-11 rounded-full border-input bg-card px-5 text-base" onClick={() => send(idea)}>{idea}</Button>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** One message from the user, and Genie's whole reply to it. */
function Exchange({ chat, message, isLast }: { chat: Chat; message: ChatMessage; isLast: boolean }) {
  const { replying } = useGenie()
  return (
    <div className={cn('space-y-3', isNew(message) && '*:animate-in *:duration-300 *:fade-in-0 *:slide-in-from-bottom-2')}>
      {message.input_type !== 'button' && (
        <p className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-sm bg-turmeric px-4 py-2 whitespace-pre-wrap">
          <span className="sr-only">You said: </span>{message.text}
        </p>
      )}
      {message.items.map((item, index) => (
        <Item key={index} chat={chat} message={message} item={item} canAnswer={isLast && !replying} />
      ))}
    </div>
  )
}

function Item({ chat, message, item, canAnswer }: { chat: Chat; message: ChatMessage; item: ChatItem; canAnswer: boolean }) {
  const { send } = useGenie()
  switch (item.type) {
    case 'text': return <p className="max-w-[92%] whitespace-pre-wrap">{item.text.trimEnd()}</p>
    case 'tool': {
      const Icon = { running: LoaderCircle, done: Check, failed: X }[item.state]
      return (
        <p data-tool className="flex items-center gap-2 text-[0.95rem] leading-snug text-muted-foreground [&:has(+[data-tool])]:mb-1">
          <Icon className={item.state === 'running' ? 'size-4 shrink-0 animate-spin' : 'size-4 shrink-0'} aria-hidden />
          {item.label}{item.state === 'running' && '…'}
        </p>
      )
    }
    case 'options': return <OptionsCard chat={chat} item={item} />
    case 'question': return <QuestionCard item={item} canAnswer={canAnswer} />
    case 'bill': return <BillCard chat={chat} item={item} />
    case 'rule': return <RuleCard chat={chat} item={item} />
    case 'order': return <OrderCard chat={chat} message={message} item={item} />
    case 'stopped': return <p className="text-muted-foreground">You stopped this reply.</p>
    case 'error': return (
      <Notice tone="danger" live>
        <p>{item.message}</p>
        {canAnswer && <Button variant="outline" className="mt-2 text-foreground" onClick={() => send(message.text)}>Try again</Button>}
      </Notice>
    )
  }
}
