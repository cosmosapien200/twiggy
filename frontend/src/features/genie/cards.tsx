import { cn } from 'cn'
import { ShieldCheck, Star } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { toast } from 'sonner'
import { messageOf, request, serverNow } from '@/api/client'
import { cartAt, chatQuery, queryClient, refreshCarts, saveProfile, useCarts, useProfile } from '@/api/queries'
import type { Chat, ChatMessage, ItemOf, Profile } from '@/api/types'
import { DishArt } from '@/components/dish-art'
import { FoodMark } from '@/components/food'
import { RunProgress } from '@/components/twig'
import { Button } from '@/components/ui/button'
import { DishControl } from '@/features/dish-row'
import { useOrder } from '@/features/watch-order'
import { DIETS } from '@/lib/constants'
import { fitsDiet } from '@/lib/diet'
import { allergenList, rupees } from '@/lib/format'
import { STAGES, STATUS } from '@/lib/order-status'
import { hasOrdered, isNew } from './chat'
import { useGenie } from './genie-context'
import approves from '@/assets/genie-approves.webp'
import cheers from '@/assets/genie-cheers.webp'
import tied from '@/assets/genie-tied.webp'

function Card({ label, children, className }: { label: string; children: ReactNode; className?: string }) {
  return <section aria-label={label} className={cn('rounded-xl border bg-card p-4', className)}>{children}</section>
}

/** Opens a menu beside the chat, or instead of it on a phone. */
function RestaurantLink({ id, name }: { id: string; name: string }) {
  const { leave } = useGenie()
  return <Link to={`/restaurants/${id}`} onClick={leave} className="font-semibold underline underline-offset-4">{name}</Link>
}

/** Cards stay in the chat, so an allergy or diet given later must still stop them. */
function useStillSafe(chat: Chat) {
  const { data: profile } = useProfile()
  const avoid = [...chat.rules.allergens, ...(profile?.allergens ?? [])]
  const diets = [chat.rules.diet, profile?.diet]
  return (dish: ItemOf<'options'>['options'][number]['dish']) =>
    !dish.allergens.some((label) => avoid.includes(label)) && diets.every((diet) => !diet || fitsDiet(dish, diet))
}

export function OptionsCard({ chat, item }: { chat: Chat; item: ItemOf<'options'> }) {
  const isSafe = useStillSafe(chat)
  return (
    <ul aria-label="Dishes from Genie" className="space-y-2.5">
      {item.options.map(({ dish, restaurant }) => (
        <li key={dish.dish_id} className="flex gap-3 rounded-xl border bg-card p-2.5">
          <DishArt name={dish.name} id={dish.dish_id} className="size-24 shrink-0 self-start rounded-lg" />
          <div className="min-w-0 flex-1">
            <p className="flex items-start gap-1.5 leading-snug font-bold">
              <FoodMark type={dish.food_type} className="mt-0.5" /> {dish.name}
            </p>
            <p className="truncate"><RestaurantLink id={restaurant.restaurant_id} name={restaurant.name} /></p>
            <p className="text-sm text-muted-foreground">
              {dish.rating !== null && <><Star className="mb-0.5 inline size-3.5 fill-current" aria-hidden /><span className="sr-only">Rated </span> {dish.rating} · </>}
              {dish.eta_minutes} min · {dish.allergens.length ? `Contains ${allergenList(dish.allergens)}` : 'No allergens listed'}
            </p>
            <div className="mt-1.5 flex items-center justify-between gap-2">
              <p className="font-bold tabular-nums">
                {rupees(dish.price)}
                {restaurant.delivery_fee !== null && restaurant.delivery_fee > 0 && <span className="text-sm font-normal"> + {rupees(restaurant.delivery_fee)} delivery</span>}
              </p>
              {isSafe(dish) ? (
                <DishControl
                  dish={{ id: dish.dish_id, name: dish.name, unsafe_reason: null }}
                  restaurantId={restaurant.restaurant_id} disabled={restaurant.delivery_fee === null}
                />
              ) : <p className="text-sm font-semibold text-unsafe">Not safe for you</p>}
            </div>
          </div>
        </li>
      ))}
    </ul>
  )
}

export function QuestionCard({ item, canAnswer }: { item: ItemOf<'question'>; canAnswer: boolean }) {
  const { send } = useGenie()
  return (
    <div>
      <p>{item.question}</p>
      {canAnswer && (
        <ul className="mt-2.5 flex flex-wrap gap-2">
          {item.answers.map((answer) => (
            <li key={answer}>
              <Button variant="outline" className="h-10 rounded-full border-input bg-card px-4 text-base" onClick={() => send(answer)}>{answer}</Button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function useExpired(expiresAt: string) {
  const [expired, setExpired] = useState(() => Date.parse(expiresAt) <= serverNow())
  useEffect(() => {
    const timer = setTimeout(() => setExpired(true), Math.max(0, Date.parse(expiresAt) - serverNow()))
    return () => clearTimeout(timer)
  }, [expiresAt])
  return expired
}

export function BillCard({ chat, item }: { chat: Chat; item: ItemOf<'bill'> }) {
  const { replying, placeOrder, send } = useGenie()
  const [placing, setPlacing] = useState(false)
  const { bill } = item
  const [sure, setSure] = useState(false)
  const expired = useExpired(bill.expires_at)
  const { data: carts } = useCarts()
  // A later bill or order from the same restaurant replaces this one.
  const all = chat.messages.flatMap((message) => message.items)
  const place = all.findIndex((other) => other.type === 'bill' && other.bill.confirmation_id === bill.confirmation_id)
  const replaced = all.slice(place + 1).some((later) =>
    (later.type === 'bill' && later.bill.restaurant_id === bill.restaurant_id) ||
    (later.type === 'order' && later.restaurant === bill.restaurant))
  const cart = cartAt(carts, bill.restaurant_id)
  const changed = carts !== undefined && !(
    cart?.items.length === bill.items.length &&
    bill.items.every((line) => cart.items.some((own) => own.dish_id === line.dish_id && own.quantity === line.quantity)))
  if (replaced) {
    return <p className="text-muted-foreground">Bill from {bill.restaurant}: {rupees(bill.bill.total)}</p>
  }
  return (
    <Card label={`Bill from ${bill.restaurant}`} className="bg-turmeric-soft">
      <p className="text-lg"><RestaurantLink id={bill.restaurant_id} name={bill.restaurant} /></p>
      <ul className="mt-2 space-y-1">
        {bill.items.map((line) => (
          <li key={line.dish_id} className="flex justify-between gap-3">
            <span>{line.quantity} × {line.name}</span>
            <span className="tabular-nums">{rupees(line.line_total)}</span>
          </li>
        ))}
      </ul>
      <dl className="mt-2 space-y-1 border-t border-foreground/25 pt-2">
        <div className="flex justify-between gap-3"><dt>Delivery fee</dt><dd>{bill.bill.delivery_fee === 0 ? 'Free' : rupees(bill.bill.delivery_fee)}</dd></div>
        {bill.bill.discount > 0 && <div className="flex justify-between gap-3 text-leaf"><dt>{bill.bill.offer ?? 'Discount'}</dt><dd>−{rupees(bill.bill.discount)}</dd></div>}
        <div className="flex items-baseline justify-between gap-3"><dt className="font-bold">To pay</dt><dd className="text-2xl font-wide">{rupees(bill.bill.total)}</dd></div>
      </dl>
      <p className="mt-2 text-[0.95rem]">To <strong>{bill.delivery_address}</strong>, in about {bill.eta_minutes} minutes</p>
      {!!bill.budget_raised_from && !!bill.budget && <p className="mt-1 font-semibold">Budget raised from {rupees(bill.budget_raised_from)} to {rupees(bill.budget)} for this order.</p>}
      {!!bill.over_budget_by && !!bill.budget && <p className="mt-1 font-semibold">This is {rupees(bill.over_budget_by)} over your {rupees(bill.budget)} budget.</p>}
      {changed && !cart ? <p className="mt-3 font-semibold">This cart is empty now.</p> : expired || changed ? (
        <>
          <p className="mt-3 font-semibold">{changed ? 'Your cart has changed since this bill.' : 'This bill has expired.'}</p>
          <Button size="lg" className="mt-2 h-11 w-full text-base font-bold" disabled={replying} onClick={() => send(`Show me a new bill from ${bill.restaurant}`)}>Get a new bill</Button>
        </>
      ) : (
        <>
          {sure && (
            <div role="alert" className="mt-3 flex items-center gap-3 rounded-lg bg-card p-2 pr-3">
              <img src={tied} alt="" width={400} height={381} className="h-20 w-auto" />
              <p className="text-[0.95rem]">Above ₹2,000, I always ask twice. Are you sure?</p>
            </div>
          )}
          <Button
            size="lg" className="mt-3 h-12 w-full text-base font-bold" disabled={placing || replying}
            onClick={(event) => {
              if (bill.is_large && !sure) return setSure(true)
              if (bill.is_large && event.detail > 1) return // a double click isn't a second yes
              setPlacing(true)
              void placeOrder(bill.confirmation_id).finally(() => setPlacing(false))
            }}
          >
            {placing ? 'Placing order…' : `${sure ? 'Yes, place order' : 'Place order'} · ${rupees(bill.bill.total)}`}
          </Button>
        </>
      )}
    </Card>
  )
}

export function RuleCard({ chat, item }: { chat: Chat; item: ItemOf<'rule'> }) {
  const { data: profile } = useProfile()
  const [busy, setBusy] = useState(false)
  const diet = item.diet && DIETS[item.diet].label
  const what = [item.allergens.length > 0 && `no ${allergenList(item.allergens)}`, diet].filter(Boolean).join(', ')
  if (!profile) return null
  const saved = item.allergens.every((label) => profile.allergens.includes(label)) && (!item.diet || profile.diet === item.diet)
  const applies = item.allergens.some((label) => chat.rules.allergens.includes(label)) || (item.diet !== null && chat.rules.diet === item.diet)

  async function run(change: () => Promise<void>) {
    setBusy(true)
    try {
      await change()
    } catch (error) {
      toast.error(messageOf(error))
    } finally {
      setBusy(false)
    }
  }
  const save = () => run(async () => {
    const { allergens, ...rest } = profile
    saveProfile(await request<Profile>('PUT', '/profile', {
      body: { ...rest, allergens: [...new Set([...allergens, ...item.allergens])], diet: item.diet ?? rest.diet },
    }))
    void refreshCarts().catch(() => {}) // a dish in a cart may not be safe any more
  })
  const remove = () => run(async () => {
    const params = new URLSearchParams(item.allergens.map((label) => ['allergens', label]))
    if (item.diet) params.set('diet', item.diet)
    const rules = await request<Chat['rules']>('DELETE', `/genie/chats/${chat.id}/rules?${params}`)
    queryClient.setQueryData(chatQuery.queryKey, (now) => now && { ...now, rules })
  })
  return (
    <Card label={`Rule for this chat: ${what}`} className="flex gap-3">
      <ShieldCheck className="mt-0.5 size-5 shrink-0 text-leaf" aria-hidden />
      <div role="status">
        <p><strong className="inline-block first-letter:uppercase">{what}</strong> {saved ? 'is saved in your profile.' : applies ? 'for the rest of this chat.' : 'was removed.'}</p>
        {!saved && applies && (
          <div className="mt-2.5 flex flex-wrap gap-2">
            <Button variant="outline" className="border-input" disabled={busy} onClick={() => void save()}>Save to profile</Button>
            <Button variant="ghost" disabled={busy} onClick={() => void remove()}>Remove</Button>
          </div>
        )}
      </div>
    </Card>
  )
}

export function OrderCard({ chat, message, item }: { chat: Chat; message: ChatMessage; item: ItemOf<'order'> }) {
  // An order can come up several times, but only its last mention needs to be live.
  const mentions = chat.messages.flatMap((message) => message.items).filter((other) => other.type === 'order' && other.order_id === item.order_id)
  if (mentions.at(-1) !== item) return <p className="text-muted-foreground">Order from {item.restaurant}: {rupees(item.total)}</p>
  return <Tracking item={item} message={message} />
}

const LARGE_ORDER = 2000 // rupees. He had to ask twice, so he cheers with all six arms

function Tracking({ item, message }: { item: ItemOf<'order'>; message: ChatMessage }) {
  const { data: order } = useOrder(item.order_id)
  const { leave, conversation } = useGenie()
  const status = order && STATUS[order.status]
  const large = item.total > LARGE_ORDER
  // In a spoken conversation he is already below, beside the microphone.
  const celebrates = hasOrdered(message) && order?.status !== 'CANCELLED' && conversation === 'off'
  return (
    <Card label={`Order from ${item.restaurant}`} className={cn('relative bg-turmeric', celebrates && 'mt-16')}>
      {celebrates && (
        <img
          src={large ? cheers : approves} alt="" width={large ? 350 : 341} height={480}
          className={cn('absolute -top-14 right-3 h-29 w-auto origin-bottom', isNew(message) && 'animate-pop')}
        />
      )}
      <div role="status" className={cn(celebrates && 'pr-22')}>
        <p className="text-xl font-wide">{status?.title ?? 'Order placed'}</p>
        <p className="mt-1">{item.restaurant} · {rupees(item.total)}</p>
      </div>
      {order && order.status !== 'CANCELLED' && (
        <div className="-mx-2 mt-1"><RunProgress stages={STAGES.map((stage) => STATUS[stage].short)} reached={STAGES.indexOf(order.status)} /></div>
      )}
      <Link to={`/orders/${item.order_id}`} onClick={leave} className="mt-3 inline-block font-bold underline underline-offset-4">
        {order?.can_cancel ? 'See or cancel this order' : 'See this order'}
      </Link>
    </Card>
  )
}
