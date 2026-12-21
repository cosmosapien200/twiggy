import { useState } from 'react'
import { useNavigate } from 'react-router'
import { toast } from 'sonner'
import { messageOf } from '@/api/client'
import { cartQuery, menuQuery, queryClient } from '@/api/queries'
import type { Order } from '@/api/types'
import { DishArt } from '@/components/dish-art'
import { Button } from '@/components/ui/button'
import { formatTime } from '@/lib/format'
import { useCartActions } from './cart-actions-context'

/**
 * Puts a past order's dishes back in the cart. Each goes through the same path as the "Add" button,
 * so an unsafe dish or a different restaurant still asks first. Prices are today's.
 */
export function OrderAgainButton({ order, className }: { order: Order; className?: string }) {
  const { add, setQuantity } = useCartActions()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)

  async function refill() {
    if (busy) return
    setBusy(true)
    try {
      const { restaurant, dishes } = await queryClient.fetchQuery(menuQuery(order.restaurant_id))
      // Check first, so that nobody clears a cart for a restaurant that can't deliver.
      if (restaurant.delivery_fee === null) return void toast.error(`${restaurant.name} is too far away to deliver to you now.`)
      const inCart = () => queryClient.getQueryData(cartQuery.queryKey)
      const missing: string[] = []
      let added = false
      const dishOf = (id: string) => dishes.find((dish) => dish.id === id)
      // Unsafe dishes go last, so refusing one doesn't stop the others.
      const items = order.items.toSorted((a, b) => Number(!!dishOf(a.dish_id)?.unsafe_reason) - Number(!!dishOf(b.dish_id)?.unsafe_reason))
      for (const { dish_id, name, quantity } of items) {
        const dish = dishOf(dish_id)
        if (!dish) {
          missing.push(name)
          continue
        }
        const before = inCart()?.items.find((item) => item.dish_id === dish_id)?.quantity ?? 0
        const ok = before >= quantity || (await add(dish, restaurant))
        if (ok) {
          added = true
          if (quantity > before + 1) await setQuantity({ dish_id, name }, quantity)
        }
        // They kept the cart they already had from somewhere else.
        const current = inCart()?.restaurant
        if (!ok && current && current.id !== restaurant.id) return
      }
      if (missing.length) toast.info(`Not on the menu any more: ${missing.join(', ')}`)
      if (added) void navigate('/cart')
    } catch (error) {
      toast.error(messageOf(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Button size="lg" className={className} disabled={busy} aria-label={`Order again from ${order.restaurant}`} onClick={() => void refill()}>
      {busy ? 'Adding…' : 'Order again'}
    </Button>
  )
}

export function LastOrder({ order }: { order: Order }) {
  return (
    <section aria-labelledby="last-order" className="flex flex-wrap items-center gap-x-5 gap-y-3 rounded-xl bg-turmeric-soft p-4 sm:flex-nowrap">
      <DishArt name={order.items[0].name} className="size-20 shrink-0 rounded-full border-4 border-card" />
      <div className="min-w-0 flex-1">
        <h2 id="last-order" className="text-xl font-wide">Same as last time?</h2>
        <p className="font-semibold">{order.restaurant} <span className="font-normal text-muted-foreground">· {formatTime(order.placed_at)}</span></p>
        <p className="line-clamp-2">{order.items.map((item) => `${item.quantity} × ${item.name}`).join(', ')}</p>
      </div>
      <OrderAgainButton order={order} className="w-full text-base font-bold sm:w-auto" />
    </section>
  )
}
