import { useRef } from 'react'
import { Link } from 'react-router'
import { useCart } from '@/api/queries'
import type { Cart, CartItem } from '@/api/types'
import { UnsafeTag } from '@/components/food'
import { Notice } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { countItems, plural, rupees } from '@/lib/format'
import { useCartActions } from './cart-actions-context'
import { Stepper } from './dish-row'

export function CartLines({ cart }: { cart: Cart }) {
  const list = useRef<HTMLUListElement>(null)
  return (
    <ul
      ref={list}
      tabIndex={-1}
      className="divide-y outline-none"
      aria-label="Dishes in your cart"
      // Removing a dish removes the focused button, so keep keyboard users in the list.
      onClick={() =>
        setTimeout(() => document.activeElement === document.body && list.current?.focus(), 400)
      }
    >
      {cart.items.map((item) => <CartLine key={item.dish_id} item={item} isOpen={cart.restaurant?.is_open ?? false} />)}
    </ul>
  )
}

function CartLine({ item, isOpen }: { item: CartItem; isOpen: boolean }) {
  const { confirmAgain, remove } = useCartActions()
  const warning = item.unsafe_reason
  return (
    <li className="py-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="leading-snug font-semibold">{item.name}</p>
          <p className="text-sm text-muted-foreground tabular-nums">{rupees(item.unit_price)} each</p>
        </div>
        <p className="font-semibold tabular-nums">{rupees(item.line_total)}</p>
      </div>
      {warning !== null && <UnsafeTag reason={warning} className="mt-1.5" />}
      {item.needs_confirmation && warning !== null ? (
        <div className="mt-3 rounded-lg bg-unsafe-soft p-3">
          <p className="font-semibold">
            You haven't agreed to this warning yet. Confirm it or remove the dish to check out.
          </p>
          <div className="mt-2.5 flex flex-wrap gap-2">
            <Button variant="outline" onClick={() => void confirmAgain(item, warning)} aria-label={`Review warning for ${item.name}`}>
              Review warning
            </Button>
            <Button variant="ghost" onClick={() => void remove(item)} aria-label={`Remove ${item.name}`}>Remove</Button>
          </div>
        </div>
      ) : (
        <div className="mt-2.5">
          <Stepper dishId={item.dish_id} name={item.name} quantity={item.quantity} canIncrease={isOpen} />
        </div>
      )}
    </li>
  )
}

export function CheckoutButton({ cart }: { cart: Cart }) {
  const pending = cart.items.filter((item) => item.needs_confirmation).length
  const closed = cart.restaurant?.is_open === false
  return (
    <div className="space-y-3">
      <div className="flex items-baseline justify-between gap-4 border-t border-foreground/30 pt-3">
        <span className="font-bold">Items total</span>
        <span className="text-xl font-bold tabular-nums">{rupees(cart.item_total)}</span>
      </div>
      <p className="text-sm text-muted-foreground">Delivery and offers are added at checkout.</p>
      {closed && (
        <Notice live>
          {cart.restaurant!.name} is closed right now. Come back when it opens, or clear your cart to order from somewhere else.
        </Notice>
      )}
      {pending > 0 && (
        <Notice tone="danger" live>
          {plural(pending, 'dish needs', 'dishes need')} your confirmation before checkout.
        </Notice>
      )}
      {closed || pending > 0 ? (
        <Button size="lg" className="h-12 w-full text-base font-bold" disabled>Go to checkout</Button>
      ) : (
        <Button size="lg" className="h-12 w-full text-base font-bold" asChild>
          <Link to="/checkout">Go to checkout</Link>
        </Button>
      )}
    </div>
  )
}

/** The cart beside search and menus on wide screens. Genie's chat can share this column later. */
export function CartAside() {
  const { data: cart, isPending, isError, refetch } = useCart()
  return (
    <aside aria-label="Your cart" className="hidden xl:block">
      <div className="sticky top-24 max-h-[calc(100dvh-7rem)] overflow-y-auto rounded-xl border p-5">
        <h2 className="text-xl font-bold">Your cart</h2>
        {isPending ? (
          <Skeleton className="mt-4 h-24" />
        ) : isError ? (
          <div className="mt-2">
            <p>Your cart didn't load.</p>
            <Button className="mt-3" variant="outline" onClick={() => void refetch()}>Try again</Button>
          </div>
        ) : cart.restaurant ? (
          <>
            <p className="text-sm">
              {plural(countItems(cart), 'item')} from{' '}
              <Link className="font-semibold underline underline-offset-2" to={`/restaurants/${cart.restaurant.id}`}>
                {cart.restaurant.name}
              </Link>
            </p>
            <CartLines cart={cart} />
            <CheckoutButton cart={cart} />
          </>
        ) : (
          <p className="mt-1 text-muted-foreground">Nothing here yet. Add a dish to get started.</p>
        )}
      </div>
    </aside>
  )
}
