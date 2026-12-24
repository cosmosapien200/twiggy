import { cn } from 'cn'
import { ArrowLeft, Search } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useLocation, useParams, useSearchParams } from 'react-router'
import { useMenu, useProfile } from '@/api/queries'
import type { Diet, Dish } from '@/api/types'
import { DishArt } from '@/components/dish-art'
import { ErrorState, Loading, Notice, PageTitle } from '@/components/states'
import { Button } from '@/components/ui/button'
import { CartAside } from '@/features/cart-contents'
import { DietPicker } from '@/features/diet-picker'
import { DishRow } from '@/features/dish-row'
import { useGenie } from '@/features/genie/genie-context'
import { RestaurantFacts } from '@/features/restaurant-card'
import { DIETS } from '@/lib/constants'
import { fitsDiet, readDiet } from '@/lib/diet'
import { plural } from '@/lib/format'

/** Menus list a dish several times, in different sizes, so each dish gets one group. */
function groupDishes(dishes: Dish[]): [string, Dish[]][] {
  const groups = new Map<string, Dish[]>()
  for (const dish of dishes) {
    const name = dish.name.replace(/\s*\([^)]*\)\s*$/, '')
    groups.set(name, [...(groups.get(name) ?? []), dish])
  }
  const best = (group: Dish[]) => Math.max(...group.map((dish) => dish.rating ?? 0))
  const unsuitable = (group: Dish[]) => Number(group.every((dish) => dish.unsafe_reason !== null))
  // What suits this person comes first, so that nobody who came for biryani lands on one they avoid.
  const sorted = [...groups].sort(([, a], [, b]) => unsuitable(a) - unsuitable(b) || best(b) - best(a))
  for (const [, group] of sorted) group.sort((a, b) => a.price - b.price)
  // A heading over a single dish would only repeat its name.
  const single = sorted.filter(([, group]) => group.length === 1).flatMap(([, group]) => group)
  const several = sorted.filter(([, group]) => group.length > 1)
  return single.length ? [...several, [several.length ? 'More dishes' : 'Menu', single]] : several
}

const anchor = (name: string) => `dish-${name.toLowerCase().replace(/[^a-z0-9]+/g, '-')}`

export function MenuPage() {
  const { id = '' } = useParams()
  const { state } = useLocation() as { state: { from?: string } | null }
  const [params] = useSearchParams()
  const wanted = params.get('dish')?.toLowerCase()
  const { data, error, isPending, refetch } = useMenu(id)
  const { open: genieOpen } = useGenie() // it takes the cart's place, and shows the carts itself
  const [find, setFind] = useState('')
  const { data: profile } = useProfile()
  const [picked, setPicked] = useState<Diet | null>(() => readDiet(params.get('diet')))
  const diet = picked ?? profile?.diet ?? 'nonveg'
  const groups = useMemo(() => {
    const words = find.trim().toLowerCase()
    return groupDishes((data?.dishes ?? []).filter((dish) =>
      dish.name.toLowerCase().includes(words) && fitsDiet(dish, diet)))
  }, [data, find, diet])

  // Someone who came for dosas should land on the dosas.
  const landed = useRef(false)
  useEffect(() => {
    if (!data || landed.current) return
    landed.current = true
    const group = wanted && groups.find(([name]) => name.toLowerCase().includes(wanted))
    if (group) document.getElementById(anchor(group[0]))?.scrollIntoView?.()
  }, [data, groups, wanted])

  if (isPending) return <Narrow><title>Menu · Twiggy</title><Loading label="Loading the menu" rows={6} /></Narrow>
  if (error) {
    return (
      <Narrow>
        <title>Menu · Twiggy</title>
        <ErrorState error={error} onRetry={() => void refetch()} action={<Button variant="outline" asChild><Link to="/">Find food</Link></Button>} />
      </Narrow>
    )
  }

  const { restaurant, dishes } = data
  const unsafe = dishes.filter((dish) => dish.unsafe_reason !== null && fitsDiet(dish, diet)).length
  // Never greet a vegetarian with a photo of chicken.
  const suitable = dishes.filter((dish) => dish.unsafe_reason === null)
  const kinds = groupDishes(suitable.length ? suitable : dishes).map(([, [dish]]) => dish).slice(0, 3)
  return (
    <div className="mx-auto max-w-[80rem] px-4 py-5 sm:px-6">
      <title>{`${restaurant.name} · Twiggy`}</title>
      <Link to={state?.from ?? '/'} className="inline-flex items-center gap-1.5 font-semibold hover:underline">
        <ArrowLeft className="size-4" aria-hidden /> {state?.from?.startsWith('/search') ? 'Back to results' : 'All restaurants'}
      </Link>
      <header className="relative isolate mt-3 grid overflow-hidden rounded-xl bg-primary text-primary-foreground md:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        <div className="self-center p-5 sm:p-8">
          <PageTitle className="sm:text-5xl">{restaurant.name}</PageTitle>
          <p className="mt-1.5 max-w-prose text-lg">{restaurant.description ?? restaurant.cuisine}</p>
          <div className="mt-3 font-semibold">
            <RestaurantFacts restaurant={restaurant}>{restaurant.area && <li>{restaurant.area}</li>}</RestaurantFacts>
          </div>
        </div>
        {/* A taste of the menu, cut on a slant. */}
        <div aria-hidden className="-order-1 -mx-6 flex h-36 gap-1.5 md:order-none md:h-64">
          {kinds.map(({ id, name }) => (
            <div key={id} className="min-w-0 flex-1 -skew-x-8 overflow-hidden">
              <DishArt name={name} id={id} className="h-full scale-125 skew-x-8" />
            </div>
          ))}
        </div>
      </header>
      <div className={cn('mt-5 grid gap-x-8', !genieOpen && 'xl:grid-cols-[minmax(0,1fr)_21rem]')}>
        <div className="min-w-0">
          <div className="space-y-3">
            {!restaurant.is_open && <Notice>{restaurant.name} is closed right now. You can fill your cart, but not order until it opens.</Notice>}
            {restaurant.delivery_fee === null && <Notice>This restaurant is too far away to deliver to you.</Notice>}
            {unsafe > 0 && (
              <Notice tone="danger">
                <strong>{plural(unsafe, 'dish', 'dishes')} here {unsafe === 1 ? "isn't" : "aren't"} safe for you.</strong> Look for the Unsafe tag.
              </Notice>
            )}
          </div>
          {dishes.length === 0 ? <p className="py-6">There's nothing on this menu right now.</p> : (
            <>
              <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-3">
                <label className="relative block min-w-56 flex-1">
                  <span className="sr-only">Search this menu</span>
                  <Search className="pointer-events-none absolute top-1/2 left-3.5 size-4.5 -translate-y-1/2" aria-hidden />
                  <input
                    type="search" value={find} onChange={(event) => setFind(event.target.value)} placeholder="Search this menu"
                    className="h-11 w-full rounded-full border border-input bg-card pr-4 pl-10 outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
                  />
                </label>
                <DietPicker value={diet} onChange={setPicked} />
              </div>
              {groups.length > 1 && (
                <nav aria-label="Dishes on this menu" className="mt-3 -mx-4 scroll-row gap-2 px-4 py-1 sm:mx-0 sm:flex-wrap sm:px-0">
                  {groups.map(([name, group]) => (
                    <Link key={name} to={{ search: params.toString(), hash: anchor(name) }} state={state} replace className="flex shrink-0 items-center gap-2 rounded-full bg-turmeric-soft py-1 pr-4 pl-1 font-semibold hover:bg-turmeric">
                      <DishArt name={group[0].name} id={group[0].id} className="size-9 rounded-full" /> {name}
                    </Link>
                  ))}
                </nav>
              )}
              {groups.length === 0 && (
                <div role="status" className="py-8 text-lg">
                  <p>{find.trim() ? 'Nothing on this menu matches that.' : `Nothing on this menu is ${DIETS[diet].label.toLowerCase()}.`}</p>
                  {diet !== 'nonveg' && <Button variant="outline" className="mt-3 border-input" onClick={() => setPicked('nonveg')}>Look in all dishes</Button>}
                </div>
              )}
            </>
          )}
          {groups.map(([name, group]) => (
            <section key={name} id={anchor(name)} aria-labelledby={`${anchor(name)}-title`} className="scroll-mt-20 pt-6">
              <h2 id={`${anchor(name)}-title`} className="text-2xl font-wide">
                {name}{group.length > 1 && name !== 'More dishes' && name !== 'Menu' && <span className="ml-2 font-sans text-base font-medium tracking-normal text-muted-foreground">{group.length} options</span>}
              </h2>
              <ul className="mt-3 grid gap-3 roomy:grid-cols-2">
                {group.map((dish) => <DishRow key={dish.id} dish={dish} restaurant={restaurant} />)}
              </ul>
            </section>
          ))}
        </div>
        {!genieOpen && <CartAside restaurant={restaurant} />}
      </div>
    </div>
  )
}

export function Narrow({ children }: { children: React.ReactNode }) {
  return <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6">{children}</div>
}
