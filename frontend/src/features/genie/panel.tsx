import { useQuery } from '@tanstack/react-query'
import { cn } from 'cn'
import { ArrowUp, MessageCirclePlus, Mic, MicOff, Square, VolumeX, X } from 'lucide-react'
import { useEffect, useRef, useState, type ComponentProps, type FormEvent } from 'react'
import { toast } from 'sonner'
import { messageOf, request } from '@/api/client'
import { chatQuery, useCarts } from '@/api/queries'
import type { Transcript } from '@/api/types'
import happy from '@/assets/genie-happy.webp'
import { Button } from '@/components/ui/button'
import { countItems } from '@/lib/format'
import { useWide } from '@/lib/use-wide'
import { hasOrdered } from './chat'
import { useGenie, type GenieTab } from './genie-context'
import { Messages } from './messages'
import { MovingGenie } from './moving-genie'
import { OrderTab } from './order-tab'
import { CantConverseError } from './use-conversation'
import { canRecord, useRecorder } from './use-recorder'
import { VoiceStage } from './voice-stage'

/** The way in, from the corner of every page. */
export function GenieButton() {
  const { open, show } = useGenie()
  const button = useRef<HTMLButtonElement>(null)
  const wasOpen = useRef(open)
  useEffect(() => {
    // Closing the panel removes the focused button, so bring keyboard users back here.
    if (wasOpen.current && !open && document.activeElement === document.body) button.current?.focus()
    wasOpen.current = open
  }, [open])
  if (open) return null
  return (
    <button
      ref={button} type="button" aria-label="Ask Genie" onClick={() => show()}
      className="group pointer-events-auto mr-3 mb-3 ml-auto block w-fit rounded-full outline-none focus-visible:ring-[4px] focus-visible:ring-foreground md:mr-6 md:mb-6"
    >
      <MovingGenie art="blinks" className="h-22 w-auto origin-bottom drop-shadow-lg transition-transform duration-200 group-hover:scale-106 md:h-28" />
    </button>
  )
}

const TABS: { id: GenieTab; label: string }[] = [{ id: 'chat', label: 'Chat' }, { id: 'order', label: 'Your carts' }]

export function GeniePanel() {
  const { open, tab, setTab, hide, startNewChat, replying } = useGenie()
  const { data: carts } = useCarts()
  const wide = useWide()
  const close = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (!open || wide) return
    close.current?.focus()
    document.body.style.overflow = 'hidden' // the page behind must not scroll
    return () => { document.body.style.overflow = '' }
  }, [open, wide])
  if (!open) return null
  const count = countItems(carts)
  return (
    <aside
      aria-label="Genie"
      onKeyDown={(event) => { if (event.key === 'Escape') hide() }}
      className="fixed inset-0 z-40 flex animate-in flex-col bg-background duration-200 fade-in-0 slide-in-from-right-8 lg:top-18 lg:left-auto lg:z-20 lg:w-[25rem] lg:border-l"
    >
      <div className="bg-turmeric-soft">
        <div className="flex h-16 items-center gap-2 pr-2 pl-3">
          <img src={happy} alt="" width={480} height={436} className="h-14 w-auto" />
          <h2 className="mr-auto text-2xl font-wide">Genie</h2>
          <Button variant="ghost" className="h-10 px-3 hover:bg-foreground/10" onClick={() => { setTab('chat'); void startNewChat() }}>
            <MessageCirclePlus aria-hidden /> New chat
          </Button>
          <Button ref={close} variant="ghost" size="icon-lg" className="hover:bg-foreground/10" aria-label="Close Genie" onClick={hide}>
            <X className="size-5" aria-hidden />
          </Button>
        </div>
        <div role="tablist" aria-label="Genie" className="grid grid-cols-2 px-3">
          {TABS.map(({ id, label }) => (
            <button
              key={id} type="button" role="tab" id={`genie-tab-${id}`} aria-selected={tab === id} aria-controls="genie-tab"
              tabIndex={tab === id ? 0 : -1}
              onClick={() => setTab(id)}
              onKeyDown={(event) => {
                if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
                const other = id === 'chat' ? 'order' : 'chat'
                setTab(other)
                document.getElementById(`genie-tab-${other}`)?.focus()
              }}
              className={cn(
                'border-b-3 py-2 font-bold outline-none focus-visible:ring-[3px] focus-visible:ring-ring/60 focus-visible:ring-inset',
                tab === id ? 'border-ember' : 'border-transparent text-muted-foreground hover:text-foreground',
              )}
            >
              {label}
              {id === 'order' && count > 0 && (
                <span className="ml-1.5 rounded-full bg-foreground px-1.5 text-sm text-turmeric tabular-nums">{count}<span className="sr-only"> {count === 1 ? 'item' : 'items'}</span></span>
              )}
            </button>
          ))}
        </div>
      </div>
      <div role="tabpanel" id="genie-tab" aria-labelledby={`genie-tab-${tab}`} className="flex min-h-0 flex-1 flex-col">
        {tab === 'chat' ? <><Messages /><Composer key={String(open)} busy={replying} /></> : <OrderTab />}
      </div>
    </aside>
  )
}

function Composer({ busy }: { busy: boolean }) {
  const { send, stop, speaking, hush, unlockVoice, conversation, startConversation, endConversation, busy: crowded } = useGenie()
  const { data: chat } = useQuery({ ...chatQuery, enabled: false }) // the messages load it
  const [text, setText] = useState('')
  const [writing, setWriting] = useState(false) // turning a recording into text
  const wide = useWide()
  const field = useRef<HTMLTextAreaElement>(null)
  const upload = useRef<AbortController | null>(null)
  useEffect(() => () => upload.current?.abort(), [])

  const recorder = useRecorder(async (recording) => {
    const controller = new AbortController()
    upload.current = controller
    setWriting(true)
    try {
      const heard = await request<Transcript>('POST', '/genie/transcripts', { body: recording, signal: controller.signal })
      if (!controller.signal.aborted) send(heard.text, 'tap')
    } catch (error) {
      if (!controller.signal.aborted) toast.error(messageOf(error))
    } finally {
      setWriting(false)
    }
  })
  const talking = recorder.state !== 'off'
  const conversing = conversation !== 'off'
  const typing = !talking && !writing && !conversing
  useEffect(() => {
    if (wide && typing) field.current?.focus() // on a phone this would open the keyboard over the chat
  }, [wide, typing])

  const submit = (event?: FormEvent) => {
    event?.preventDefault()
    if (busy || !text.trim()) return
    send(text.trim())
    setText('')
  }
  const talk = async () => {
    hush()
    unlockVoice()
    try {
      try {
        await startConversation()
      } catch (error) {
        if (!(error instanceof CantConverseError)) throw error
        await recorder.start() // the user presses a button when they have finished
      }
    } catch (error) {
      const refused = error instanceof DOMException && error.name === 'NotAllowedError'
      toast.error(refused
        ? "Twiggy can't use your microphone. Allow it in your browser's settings, or type instead."
        : "We couldn't find a microphone that works. You can type instead.")
    }
  }
  if (!typing) {
    const status = writing || conversation === 'writing' ? 'Writing what you said…'
      : recorder.state === 'starting' || conversation === 'starting' ? 'Getting ready to listen…'
        : busy ? (crowded ? 'Lots of orders right now, one moment…' : 'Genie is thinking…')
          : speaking ? 'Talk to interrupt Genie'
            : conversation === 'hearing' ? 'Go on, I’m listening…' : 'Listening…'
    const last = chat?.messages.at(-1)
    const mood = (busy || speaking) && last && hasOrdered(last) ? 'approves'
      : busy || writing || conversation === 'writing' ? 'thinks'
        : speaking ? 'speaks' : 'listens'
    return (
      <section aria-label="Voice" className="short:flex short:items-center animate-in border-t bg-linear-to-b from-turmeric-soft to-card pt-4 pb-[max(0.75rem,env(safe-area-inset-bottom))] duration-300 fade-in-0 slide-in-from-bottom-4">
        <VoiceStage mood={mood} />
        <div className="short:flex-1">
          <p className="mt-2 text-center text-lg leading-tight font-bold">
            <span role="status">{status}</span>
            {recorder.state === 'recording' && <span className="ml-2 font-normal text-muted-foreground tabular-nums">0:{String(recorder.seconds).padStart(2, '0')}</span>}
          </p>
          <div className="mt-2.5 flex min-h-11 justify-center gap-2 px-3">
            {conversing && busy && <VoiceButton onClick={stop}><Square className="size-3.5 fill-current" aria-hidden /> Stop</VoiceButton>}
            {conversing && !busy && speaking && <VoiceButton onClick={hush}><VolumeX aria-hidden /> Stop speaking</VoiceButton>}
            {conversing && <VoiceButton autoFocus onClick={endConversation}><MicOff aria-hidden /> End</VoiceButton>}
            {talking && <VoiceButton onClick={recorder.cancel}><X aria-hidden /> Cancel</VoiceButton>}
            {recorder.state === 'recording' && (
              <Button type="button" className="h-11 rounded-full px-5 text-base font-bold" aria-label="Send what I said" autoFocus onClick={recorder.finish}>
                <ArrowUp aria-hidden /> Send
              </Button>
            )}
          </div>
        </div>
      </section>
    )
  }
  return (
    <form onSubmit={submit} className="border-t bg-card px-3 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
      {speaking && (
        <Button type="button" variant="outline" className="mx-auto mb-2 flex h-10 rounded-full border-input bg-card text-base" onClick={hush}>
          <VolumeX aria-hidden /> Stop speaking
        </Button>
      )}
      <div className="flex items-end gap-2 rounded-3xl border border-input bg-background py-1.5 pr-1.5 pl-4 focus-within:ring-[3px] focus-within:ring-ring/50">
        <label htmlFor="genie-message" className="sr-only">Message Genie</label>
        <textarea
          ref={field} id="genie-message" rows={1} maxLength={2000} value={text} placeholder="What are you craving?"
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            // Enter also picks a word while typing in Hindi and other languages.
            if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) submit(event)
          }}
          className="field-sizing-content max-h-32 min-h-9 flex-1 resize-none bg-transparent py-1.5 text-base outline-none placeholder:text-muted-foreground"
        />
        {busy ? (
          <Button type="button" size="icon" className="rounded-full bg-foreground text-background hover:bg-foreground/85" aria-label="Stop" onClick={stop}>
            <Square className="size-3.5 fill-current" aria-hidden />
          </Button>
        ) : !text.trim() && canRecord() ? (
          <Button type="button" size="icon" className="rounded-full" aria-label="Talk to Genie" onClick={() => void talk()}>
            <Mic className="size-5" aria-hidden />
          </Button>
        ) : (
          <Button type="submit" size="icon" className="rounded-full" aria-label="Send" disabled={!text.trim()}>
            <ArrowUp className="size-5" aria-hidden />
          </Button>
        )}
      </div>
      <p className="mt-1.5 text-center text-sm text-muted-foreground">
        Genie is an AI. Check the bill before you order. Google may use some chats to improve its products.
      </p>
    </form>
  )
}

const VoiceButton = (props: ComponentProps<typeof Button>) =>
  <Button type="button" variant="outline" className="h-11 rounded-full border-input bg-card px-5 text-base" {...props} />
