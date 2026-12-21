import { cn } from 'cn'
import { LoaderCircle, Minus, Plus, Star, Trash2 } from 'lucide-react'
import { useLayoutEffect, useRef } from 'react'
import { useCart } from '@/api/queries'
import type { Dish, Restaurant } from '@/api/types'
import { FoodMark, Spice, UnsafeTag } from '@/components/food'
import { Button } from '@/components/ui/button'
import { MAX_QUANTITY } from '@/lib/constants'
import { allergenList, rupees } from '@/lib/format'
import { useCartActions } from './cart-actions-context'

/** `total` is only known in search: one portion with delivery and automatic offers. */
export function DishRow({
  dish, restaurant, total, headingLevel: Heading = 'h3',
}: { dish: Dish; restaurant: Restaurant; total?: number; headingLevel?: 'h3' | 'h4' }) {
  const unsafe = dish.unsafe_reason !== null
  const canAdd = restaurant.delivery_fee !== null // a closed restaurant only blocks checkout
  return (
    <li className={cn('flex gap-4 py-4', unsafe && '-mx-3 rounded-lg bg-unsafe-soft px-3')}>
      <div className="min-w-0 flex-1">
        <div className="flex items-start gap-2">
          <FoodMark type={dish.food_type} className="mt-[0.2rem]" />
          <Heading className="text-lg leading-snug font-bold">{dish.name}</Heading>
        </div>
        {unsafe && <UnsafeTag reason={dish.unsafe_reason!} className="mt-1.5" />}
        {dish.description && (
          <p className="mt-1 line-clamp-2 text-muted-foreground">{dish.description}</p>
        )}
        <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[0.95rem] font-snug">
          {dish.rating !== null && <li><Rating value={dish.rating} /></li>}
          <li>{dish.eta_minutes} min</li>
          {dish.spice_level !== null && <li><Spice level={dish.spice_level} /></li>}
          {dish.is_jain && <li>Jain</li>}
          <li className={dish.allergens_known ? '' : 'font-bold'}>
            {!dish.allergens_known
              ? 'Allergens not confirmed'
              : dish.allergens.length > 0
                ? `Contains ${allergenList(dish.allergens)}`
                : 'No allergens listed'}
            {!dish.allergens_known && dish.allergens.length > 0 &&
              `, lists ${allergenList(dish.allergens)}`}
          </li>
        </ul>
      </div>
      <div className="flex w-28 shrink-0 flex-col items-end gap-2.5 text-right">
        <p className="leading-tight tabular-nums">
          <span className="text-lg font-bold">{rupees(total ?? dish.price)}</span>
          {total !== undefined && (
            <>
              <span className="block text-sm">delivered</span>
              {total !== dish.price && (
                <span className="block text-sm text-muted-foreground">Dish {rupees(dish.price)}</span>
              )}
            </>
          )}
        </p>
        <DishControl dish={dish} restaurant={restaurant} disabled={!canAdd} />
      </div>
    </li>
  )
}

export function Rating({ value }: { value: number }) {
  return (
    <span className="inline-flex items-center gap-1 tabular-nums">
      <Star className="size-3.5 fill-current" aria-hidden />
      <span className="sr-only">Rated </span>
      {value.toFixed(1)}
    </span>
  )
}

function DishControl({
  dish, restaurant, disabled,
}: { dish: Dish; restaurant: Restaurant; disabled: boolean }) {
  const { data: cart } = useCart()
  const { add, busyDishes } = useCartActions()
  const container = useRef<HTMLDivElement>(null)
  const quantity = cart?.items.find((item) => item.dish_id === dish.id)?.quantity ?? 0

  // Swapping "Add" for the stepper (or back) removes the focused button, so move focus along.
  const inCart = quantity > 0
  const wasInCart = useRef(inCart)
  const used = useRef(false)
  useLayoutEffect(() => {
    if (wasInCart.current === inCart) return
    wasInCart.current = inCart
    if (used.current && document.activeElement === document.body) {
      container.current?.querySelector<HTMLElement>('button:last-of-type')?.focus()
    }
    used.current = false
  }, [inCart])

  const busy = busyDishes.has(dish.id)
  return (
    <div ref={container} onClickCapture={() => (used.current = true)}>
      {inCart ? (
        <Stepper dishId={dish.id} name={dish.name} quantity={quantity} canIncrease={!disabled} />
      ) : (
        <Button
          variant="outline"
          className="h-10 w-24 border-primary bg-background text-base font-bold text-primary hover:bg-primary hover:text-primary-foreground"
          disabled={disabled}
          aria-disabled={busy}
          aria-label={`Add ${dish.name}`}
          onClick={() => void add(dish, restaurant)}
        >
          {busy ? <LoaderCircle className="animate-spin" aria-hidden /> : 'Add'}
        </Button>
      )}
    </div>
  )
}

export function Stepper({
  dishId, name, quantity, canIncrease = true,
}: { dishId: string; name: string; quantity: number; canIncrease?: boolean }) {
  const { setQuantity, remove, busyDishes } = useCartActions()
  const busy = busyDishes.has(dishId)
  const button = 'grid size-10 place-items-center outline-none hover:bg-white/15 focus-visible:ring-[3px] focus-visible:ring-inset focus-visible:ring-turmeric disabled:opacity-40'
  return (
    <div
      role="group"
      aria-label={`Quantity of ${name}`}
      className={cn('inline-flex items-center overflow-hidden rounded-md bg-primary text-primary-foreground', busy && 'opacity-70')}
    >
      <button
        type="button"
        className={button}
        aria-label={quantity === 1 ? `Remove ${name}` : `One less ${name}`}
        onClick={() =>
          void (quantity === 1
            ? remove({ dish_id: dishId })
            : setQuantity({ dish_id: dishId, name }, quantity - 1))
        }
      >
        {quantity === 1 ? <Trash2 className="size-4" /> : <Minus className="size-4" />}
      </button>
      <span className="w-6 text-center font-bold tabular-nums" aria-live="polite">{quantity}</span>
      <button
        type="button"
        className={button}
        aria-label={`One more ${name}`}
        disabled={!canIncrease || quantity >= MAX_QUANTITY}
        onClick={() => void setQuantity({ dish_id: dishId, name }, quantity + 1)}
      >
        <Plus className="size-4" />
      </button>
    </div>
  )
}
