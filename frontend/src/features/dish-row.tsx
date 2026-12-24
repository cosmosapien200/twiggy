import { cn } from 'cn'
import { LoaderCircle, Minus, Plus, Star, Trash2 } from 'lucide-react'
import { useLayoutEffect, useRef } from 'react'
import { cartAt, useCarts } from '@/api/queries'
import type { Dish, Restaurant } from '@/api/types'
import { DishArt } from '@/components/dish-art'
import { FoodMark, Spice, UnsafeTag } from '@/components/food'
import { Button } from '@/components/ui/button'
import { MAX_QUANTITY } from '@/lib/constants'
import { allergenList, rupees } from '@/lib/format'
import { useCartActions, type DishToAdd } from './cart-actions-context'

/** A dish on a menu: picture on the left, everything needed to decide on the right. */
export function DishRow({ dish, restaurant }: { dish: Dish; restaurant: Restaurant }) {
  const unsafe = dish.unsafe_reason !== null
  const canAdd = restaurant.delivery_fee !== null // a closed restaurant only blocks checkout
  return (
    <li className={cn('flex min-w-0 gap-3.5 rounded-xl border bg-card p-3', unsafe && 'border-unsafe/40 bg-unsafe-soft')}>
      <DishArt name={dish.name} id={dish.id} className="size-24 shrink-0 rounded-lg" />
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex items-start gap-2">
          <FoodMark type={dish.food_type} className="mt-[0.2rem]" />
          <h3 className="text-[1.05rem] leading-snug font-bold">{dish.name}</h3>
        </div>
        {unsafe && <UnsafeTag reason={dish.unsafe_reason!} className="mt-1" />}
        {dish.description && <p className="mt-0.5 line-clamp-2 text-sm text-muted-foreground">{dish.description}</p>}
        <ul className="mt-1 flex flex-wrap gap-x-3 text-[0.95rem] font-snug">
          {dish.rating !== null && <li><Rating value={dish.rating} /></li>}
          <li>{dish.eta_minutes} min</li>
          {dish.spice_level !== null && <li><Spice level={dish.spice_level} /></li>}
          {dish.is_jain && <li>Jain</li>}
          <li className={dish.allergens_known ? 'text-muted-foreground' : 'font-bold'}>
            {!dish.allergens_known
              ? 'Allergens not confirmed'
              : dish.allergens.length > 0
                ? `Contains ${allergenList(dish.allergens)}`
                : 'No allergens listed'}
            {!dish.allergens_known && dish.allergens.length > 0 &&
              `, lists ${allergenList(dish.allergens)}`}
          </li>
        </ul>
        <div className="mt-auto flex items-center justify-between gap-3 pt-2">
          <p className="text-xl font-wide tabular-nums">{rupees(dish.price)}</p>
          <DishControl dish={dish} restaurantId={restaurant.id} disabled={!canAdd} />
        </div>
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

/** "Add", which turns into a stepper once the dish is in the cart. */
export function DishControl({
  dish, restaurantId, disabled,
}: { dish: DishToAdd; restaurantId: string; disabled: boolean }) {
  const { data: carts } = useCarts()
  const { add, busyDishes } = useCartActions()
  const container = useRef<HTMLDivElement>(null)
  const quantity = cartAt(carts, restaurantId)?.items.find((item) => item.dish_id === dish.id)?.quantity ?? 0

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
          className="h-10 w-24 rounded-full text-base font-bold"
          disabled={disabled}
          aria-disabled={busy}
          aria-label={`Add ${dish.name}`}
          onClick={() => void add(dish)}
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
  const button = 'grid size-10 place-items-center outline-none hover:bg-foreground/10 focus-visible:ring-[3px] focus-visible:ring-inset focus-visible:ring-foreground disabled:opacity-40'
  return (
    <div
      role="group"
      aria-label={`Quantity of ${name}`}
      className={cn('inline-flex items-center overflow-hidden rounded-full bg-primary text-primary-foreground', busy && 'opacity-70')}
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
      <span className="min-w-6 text-center font-bold tabular-nums" aria-live="polite">{quantity}</span>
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
