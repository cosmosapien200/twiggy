import { ArrowUp } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import suggests from '@/assets/genie-suggests.webp'
import { Button } from '@/components/ui/button'
import { ideasAt } from './chat'
import { useGenie } from './genie-context'

/** The home page's way to start a chat. Its examples suit the time of day. */
export function AskGenie() {
  const { show, open, replying } = useGenie()
  const [text, setText] = useState('')
  if (open) return null
  const ask = (message: string) => {
    show(replying ? undefined : message)
    setText('')
  }
  const submit = (event: FormEvent) => {
    event.preventDefault()
    ask(text.trim())
  }
  return (
    <section aria-labelledby="ask-genie" className="flex items-center gap-4 rounded-xl bg-turmeric-soft p-4 sm:gap-7 sm:px-7 sm:py-5">
      <img src={suggests} alt="" width={480} height={445} className="hidden h-36 w-auto shrink-0 sm:block" />
      <div className="min-w-0 flex-1">
        <h2 id="ask-genie" className="text-2xl font-wide">Can't decide? Ask Genie</h2>
        <form onSubmit={submit} className="mt-2.5 flex items-center gap-2 rounded-full border border-input bg-card py-1 pr-1 pl-5 focus-within:ring-[3px] focus-within:ring-ring/50">
          <label htmlFor="ask-genie-text" className="sr-only">Ask Genie</label>
          <input id="ask-genie-text" autoComplete="off" maxLength={2000} value={text} onChange={(event) => setText(event.target.value)} placeholder="Something spicy, and not too heavy" className="h-10 min-w-0 flex-1 bg-transparent text-lg outline-none placeholder:text-muted-foreground" />
          <Button type="submit" size="icon-lg" className="rounded-full" aria-label="Ask"><ArrowUp className="size-5" aria-hidden /></Button>
        </form>
        <ul className="mt-3 flex flex-wrap gap-2">
          {ideasAt(new Date().getHours()).map((idea) => (
            <li key={idea}><Button variant="outline" className="h-9 rounded-full border-input bg-card text-base" onClick={() => ask(idea)}>{idea}</Button></li>
          ))}
        </ul>
      </div>
    </section>
  )
}
