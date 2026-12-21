import { ArrowLeft } from 'lucide-react'
import { useMemo } from 'react'
import { Link, useLocation, useParams } from 'react-router'
import { useMenu } from '@/api/queries'
import type { Dish } from '@/api/types'
import { ErrorState, Loading, Notice, PageTitle } from '@/components/states'
import { Button } from '@/components/ui/button'
import { CartAside } from '@/features/cart-contents'
import { DishRow } from '@/features/dish-row'
import { plural } from '@/lib/format'
import { RestaurantFacts } from './search'

export function MenuPage() {
  const { id = '' } = useParams()
  const { state } = useLocation() as { state: { search?: string } | null }
  const { data, error, isPending, refetch } = useMenu(id)
  const cuisines = useMemo(() => {
    const groups = new Map<string, Dish[]>()
    for (const dish of data?.dishes ?? []) {
      groups.set(dish.cuisine, [...(groups.get(dish.cuisine) ?? []), dish])
    }
    return [...groups]
  }, [data])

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
  const unsafe = dishes.filter((dish) => dish.unsafe_reason !== null).length
  return (
    <>
      <title>{`${restaurant.name} · Twiggy`}</title>
      <div className="bg-turmeric pt-2 pb-7">
        <div className="mx-auto max-w-[72rem] px-4 sm:px-6">
          <Link to={{ pathname: '/', search: state?.search }} className="inline-flex items-center gap-1.5 font-semibold hover:underline"><ArrowLeft className="size-4" aria-hidden /> {state?.search ? 'Back to results' : 'All restaurants'}</Link>
          <PageTitle className="mt-4 max-w-[22ch] sm:text-5xl">{restaurant.name}</PageTitle>
          {restaurant.description && <p className="mt-2 max-w-prose text-lg">{restaurant.description}</p>}
          <div className="mt-3 font-medium">
            <RestaurantFacts restaurant={restaurant}>{restaurant.area && <li>{restaurant.area}</li>}</RestaurantFacts>
          </div>
        </div>
      </div>
      <div className="mx-auto grid max-w-[72rem] gap-x-10 px-4 py-6 sm:px-6 xl:grid-cols-[minmax(0,1fr)_20rem]">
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
          {dishes.length === 0 && <p className="py-6">There's nothing on this menu right now.</p>}
          {cuisines.map(([cuisine, group]) => (
            <section key={cuisine} aria-label={cuisine} className="mt-7">
              <h2 className="border-b-2 border-foreground/80 pb-2 text-2xl font-wide">{cuisine}</h2>
              <ul className="divide-y">
                {group.map((dish) => <DishRow key={dish.id} dish={dish} restaurant={restaurant} />)}
              </ul>
            </section>
          ))}
        </div>
        <CartAside />
      </div>
    </>
  )
}

export function Narrow({ children }: { children: React.ReactNode }) {
  return <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6">{children}</div>
}
