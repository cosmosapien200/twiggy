import { cn } from 'cn'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { isFinished, ordersQuery, useDishTypes, useProfile } from '@/api/queries'
import type { Diet, Profile } from '@/api/types'
import hero from '@/assets/hero.webp'
import { Hills } from '@/components/twig'
import { Coupons } from '@/features/coupons'
import { DishRail } from '@/features/dish-rail'
import { useFilters } from '@/features/filters'
import { AskGenie } from '@/features/genie/ask-genie'
import { useGenie } from '@/features/genie/genie-context'
import { LastOrder } from '@/features/order-again'
import { RestaurantList } from '@/features/restaurant-list'
import { COUPONS_ENABLED } from '@/lib/offers'
import { DIETS } from '@/lib/constants'
import { readDiet } from '@/lib/diet'
import { allergenList } from '@/lib/format'

export function HomePage() {
  const filters = useFilters()
  const { data: profile } = useProfile()
  const { data: dishTypes } = useDishTypes()
  const { data: orders } = useQuery(ordersQuery)
  const { open } = useGenie()
  const lastOrder = orders?.find(({ status }) => status === 'DELIVERED')
  const current = orders?.find((order) => !isFinished(order))
  return (
    <>
      <title>Twiggy · Food near you</title>
      <div className="relative isolate overflow-hidden bg-turmeric">
        <img
          src={hero} alt="" width={1600} height={800}
          className={cn(
            'absolute -top-6 -right-24 -z-10 h-[calc(100%+3rem)] w-auto max-w-none [mask-image:linear-gradient(90deg,transparent_4%,#000_38%)] max-md:opacity-25 md:-right-56 lg:-right-10',
            open && 'lg:max-[84rem]:-right-24 lg:max-[84rem]:opacity-25', // the title needs the room
          )}
        />
        <div className="mx-auto max-w-[80rem] px-4 pt-6 pb-12 sm:px-6 sm:pt-9 sm:pb-20">
          <h1 className="text-4xl font-wide sm:text-6xl">What should<br />Twiggy fetch?</h1>
          {profile && <SafetyLine profile={profile} diet={readDiet(filters.get('diet')) ?? profile.diet} />}
        </div>
        <Hills className="absolute inset-x-0 -bottom-px" />
      </div>
      <div className="mx-auto max-w-[80rem] space-y-9 px-4 py-5 sm:px-6">
        {current && (
          <Link to={`/orders/${current.id}`} className="flex items-center justify-between gap-4 rounded-xl bg-foreground px-5 py-3.5 text-background">
            <span>Your order from <strong>{current.restaurant}</strong> is in progress.</span>
            <span className="shrink-0 font-bold text-turmeric">Track it</span>
          </Link>
        )}
        <AskGenie />
        <DishRail />
        {lastOrder && <LastOrder order={lastOrder} />}
        {COUPONS_ENABLED && <Coupons dishTypes={dishTypes} orders={orders} />}
        <RestaurantList filters={filters} title="Restaurants near you" />
      </div>
    </>
  )
}

/** Reminds people what every result was checked against, and where to change it. */
function SafetyLine({ profile, diet: shown }: { profile: Profile; diet: Diet }) {
  const diet = shown === 'nonveg' ? null : DIETS[shown].label.toLowerCase()
  const allergens = allergenList(profile.allergens)
  return (
    <p className="mt-3 max-w-[34ch] text-lg text-pretty">
      {diet && <>Showing <strong>{diet}</strong> dishes</>}
      {allergens && <>{diet ? ', checked' : 'Checking every dish'} for <strong>{allergens}</strong></>}
      {!diet && !allergens && 'Showing every dish'}.{' '}
      <Link to="/profile" className="font-bold whitespace-nowrap underline underline-offset-4">Change</Link>
    </p>
  )
}
