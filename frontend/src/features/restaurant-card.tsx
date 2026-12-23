import type { ReactNode } from 'react'
import { Link, useLocation } from 'react-router'
import type { Restaurant, SearchResult } from '@/api/types'
import { DishArt } from '@/components/dish-art'
import { FoodMark, UnsafeTag } from '@/components/food'
import { readDiet } from '@/lib/diet'
import { rupees } from '@/lib/format'
import { Rating } from './dish-row'

/** A different dish for each restaurant, so that neighbours on the home page don't all look alike. */
const signature = ({ restaurant, dishes }: SearchResult) =>
  dishes[Number(restaurant.id.replace(/\D/g, '')) % dishes.length]

/** One restaurant in a list. With `showDish`, it also names the dish that matched the search. */
export function RestaurantCard({ result, dishType, showDish }: { result: SearchResult; dishType?: string | null; showDish?: boolean }) {
  const { restaurant, dishes, matching_dishes, from_price, from_minutes } = result
  const { pathname, search } = useLocation() // so the menu can link back to this same list
  const best = dishes[0]
  const diet = readDiet(new URLSearchParams(search).get('diet'))
  const wanted = new URLSearchParams({ ...(dishType && { dish: dishType }), ...(diet && { diet }) })
  return (
    <li className="group relative flex min-w-0 gap-4 rounded-xl bg-card p-3 shadow-sm ring-1 ring-border transition duration-300 has-[a:focus-visible]:ring-[3px] has-[a:focus-visible]:ring-ring/60 hover:-translate-y-1 hover:shadow-xl hover:shadow-ember/15 sm:flex-col sm:gap-0 sm:p-0">
      <div className="relative size-28 shrink-0 overflow-hidden rounded-lg sm:aspect-[16/9] sm:size-auto sm:rounded-b-none sm:rounded-t-xl">
        <DishArt name={(showDish ? best : signature(result)).name} className="size-full transition-transform duration-500 group-hover:scale-105" />
        <span className="absolute bottom-3 left-3 hidden rounded-full bg-card px-3 py-1 font-bold shadow-md sm:block">{from_minutes} min</span>
      </div>
      <div className="flex min-w-0 flex-1 flex-col sm:p-4">
        <div className="flex items-start justify-between gap-2">
          <h3 className="text-xl leading-tight font-wide">
            <Link
              to={{ pathname: `/restaurants/${restaurant.id}`, search: wanted.toString() }}
              state={{ from: pathname + search }}
              className="outline-none after:absolute after:inset-0 after:rounded-xl focus-visible:ring-0"
            >
              {restaurant.name}
            </Link>
          </h3>
          {restaurant.rating !== null && (
            <span className="shrink-0 rounded-sm bg-leaf px-1.5 py-0.5 text-sm font-bold text-white"><Rating value={restaurant.rating} /></span>
          )}
        </div>
        <p className="mt-0.5 text-muted-foreground">
          {restaurant.cuisine}
          {restaurant.price_band !== null && <PriceLevel level={restaurant.price_band} />}
        </p>
        <p className="mt-1 font-semibold"><span className="sm:sr-only">{from_minutes} min · </span>{restaurant.distance_km} km away</p>
        {!restaurant.is_open && <p className="mt-1 w-fit rounded-sm bg-foreground px-1.5 text-sm font-bold text-background">Closed now</p>}
        <div className="mt-auto pt-1.5">
          {showDish ? (
            <>
              <p className="flex items-start gap-1.5 leading-snug">
                <FoodMark type={best.food_type} className="mt-0.5" />
                <span className="min-w-0">{best.name}</span>
                <span className="ml-auto font-bold tabular-nums">{rupees(best.price)}</span>
              </p>
              {best.unsafe_reason !== null && <UnsafeTag reason={best.unsafe_reason} className="mt-1" />}
              {matching_dishes > 1 && <p className="text-sm text-muted-foreground">and {matching_dishes - 1} more like it</p>}
            </>
          ) : (
            <p className="text-sm text-muted-foreground">{rupees(from_price)} and up · {deliveryText(restaurant.delivery_fee)}</p>
          )}
        </div>
      </div>
    </li>
  )
}

function PriceLevel({ level }: { level: number }) {
  return (
    <>
      {' · '}
      <span aria-hidden>{'₹'.repeat(level)}</span>
      <span className="sr-only">price level {level} of 4</span>
    </>
  )
}

function deliveryText(fee: number | null) {
  if (fee === null) return 'Too far to deliver'
  return fee === 0 ? 'Free delivery' : `${rupees(fee)} delivery fee`
}

export function RestaurantFacts({ restaurant, children }: { restaurant: Restaurant; children?: ReactNode }) {
  return (
    <ul className="flex flex-wrap items-center gap-x-4 gap-y-1">
      {!restaurant.is_open && <li className="rounded-sm bg-foreground px-1.5 text-sm font-bold text-background">Closed now</li>}
      {restaurant.rating !== null && <li><Rating value={restaurant.rating} /></li>}
      <li>{restaurant.distance_km} km away</li>
      <li>{deliveryText(restaurant.delivery_fee)}</li>
      {restaurant.open_hours && <li>Hours {restaurant.open_hours.replace('-', '–')}</li>}
      {children}
    </ul>
  )
}

