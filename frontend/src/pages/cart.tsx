import { cn } from 'cn'
import { useEffect, useRef } from 'react'
import { Link, useParams } from 'react-router'
import { cartAt, useCarts } from '@/api/queries'
import type { Cart } from '@/api/types'
import { DishArt } from '@/components/dish-art'
import { EmptyState, ErrorState, Loading, PageTitle } from '@/components/states'
import { Button } from '@/components/ui/button'
import { useCartActions } from '@/features/cart-actions-context'
import { CartLines, CheckoutButton } from '@/features/cart-contents'
import { countItems, plural, rupees } from '@/lib/format'
import { Narrow } from './menu'

/** One cart for each restaurant, each ordered on its own. The address says which one is open. */
export function CartPage() {
  const { restaurantId } = useParams()
  const { data: carts, error, isPending, refetch } = useCarts()
  if (!carts?.length) {
    return (
      <Narrow>
        <title>Your carts · Twiggy</title>
        <PageTitle>Your carts</PageTitle>
        <div className="mt-3">
          {isPending ? (
            <Loading label="Loading your carts" rows={2} />
          ) : !carts ? (
            <ErrorState error={error} onRetry={() => void refetch()} />
          ) : (
            <EmptyState title="Your cart is empty" action={<Button size="lg" asChild><Link to="/">Find food</Link></Button>}>
              Add a dish and it will show up here.
            </EmptyState>
          )}
        </div>
      </Narrow>
    )
  }
  // The open cart may just have been emptied or ordered.
  const open = cartAt(carts, restaurantId) ?? carts[0]
  const several = carts.length > 1
  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
      <title>Your carts · Twiggy</title>
      <PageTitle>{several ? 'Your carts' : 'Your cart'}</PageTitle>
      {several && <p className="mt-1 text-lg">{carts.length} restaurants. Each one is a separate order.</p>}
      <div className="mt-5 grid grid-cols-[minmax(0,1fr)] gap-x-10 gap-y-5 roomy:grid-cols-[19rem_minmax(0,1fr)]">
        <nav aria-label="Your carts" className={cn(!several && 'hidden roomy:block')}>
          <ul className="-mx-4 scroll-row gap-3 px-4 py-1 sm:-mx-6 sm:px-6 roomy:mx-0 roomy:flex-col roomy:overflow-visible roomy:p-0">
            {carts.map((cart) => <CartTab key={cart.restaurant.id} cart={cart} open={cart === open} />)}
          </ul>
        </nav>
        <OpenCart key={open.restaurant.id} cart={open} />
      </div>
    </div>
  )
}

function CartTab({ cart, open }: { cart: Cart; open: boolean }) {
  const { restaurant, items, item_total } = cart
  const tab = useRef<HTMLLIElement>(null)
  // On phones the row scrolls, and the open cart may be out of sight.
  useEffect(() => {
    if (open) tab.current?.scrollIntoView?.({ inline: 'center', block: 'nearest' })
  }, [open])
  return (
    <li ref={tab} className="w-72 shrink-0 roomy:w-auto">
      <Link
        to={`/cart/${restaurant.id}`} replace preventScrollReset aria-current={open ? 'true' : undefined}
        className={cn(
          'flex h-full items-center gap-3 rounded-xl border-2 p-2.5 outline-none focus-visible:ring-[3px] focus-visible:ring-ring/60',
          open ? 'border-ember bg-turmeric-soft' : 'border-border bg-card hover:border-ember/50',
        )}
      >
        <DishArt name={items[0].name} id={items[0].dish_id} className="size-16 shrink-0 rounded-lg" />
        <span className="min-w-0">
          <span className="block truncate text-lg leading-tight font-bold">{restaurant.name}</span>
          <span className="block tabular-nums">{plural(countItems([cart]), 'item')} · {rupees(item_total)}</span>
          {!restaurant.is_open && <span className="mt-0.5 block w-fit rounded-sm bg-foreground px-1.5 text-sm font-bold text-background">Closed now</span>}
        </span>
      </Link>
    </li>
  )
}

function OpenCart({ cart }: { cart: Cart }) {
  const { clear } = useCartActions()
  const { restaurant } = cart
  return (
    <section aria-labelledby="open-cart" className="h-fit min-w-0 rounded-xl border bg-card p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <h2 id="open-cart" className="text-2xl font-wide">{restaurant.name}</h2>
        <Button variant="link" className="px-0 text-base" onClick={() => void clear(restaurant)}>Clear this cart</Button>
      </div>
      <CartLines cart={cart} />
      <p className="border-t py-4">
        <Link to={`/restaurants/${restaurant.id}`} className="font-semibold underline underline-offset-4">Add more dishes</Link>
      </p>
      <CheckoutButton cart={cart} />
    </section>
  )
}
