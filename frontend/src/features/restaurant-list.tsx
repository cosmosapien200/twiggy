import { cn } from 'cn'
import { Link } from 'react-router'
import { useProfile, useSearch } from '@/api/queries'
import type { Profile } from '@/api/types'
import { EmptyState, ErrorState } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { plural } from '@/lib/format'
import { FilterBar, MOST, PAGE, type Filters } from './filters'
import { RestaurantCard } from './restaurant-card'

/** Restaurants near the user, with filters. The home page and the results page both use it. */
export function RestaurantList({ filters, title, page = false }: { filters: Filters; title: string; page?: boolean }) {
  const { data: profile } = useProfile()
  const { data, error, isPending, isPlaceholderData, refetch } = useSearch(filters.query)
  const limit = Number(filters.get('limit')) || PAGE
  const dishType = filters.get('dish')
  const Heading = page ? 'h1' : 'h2'
  return (
    <section aria-labelledby="restaurants">
      <Heading id="restaurants" className="text-2xl font-wide sm:text-3xl">{title}</Heading>
      <p className="mt-1 text-muted-foreground">
        <span role="status">
          {data && !isPlaceholderData && (data.matching_restaurants === 0 ? 'No matches' : plural(data.matching_restaurants, 'restaurant'))}
        </span>
        {!!data?.matching_restaurants && profile?.latitude === null && (
          <>. Distances are from the centre of {profile.city}. <Link to="/profile#address" className="font-semibold whitespace-nowrap text-ember underline underline-offset-4">Set your location</Link></>
        )}
      </p>
      <div className="mt-3"><FilterBar filters={filters} budget={profile?.default_budget} /></div>
      <div className={cn('mt-5 transition-opacity', isPlaceholderData && 'opacity-50')} aria-busy={isPlaceholderData || isPending}>
        {isPending ? (
          <div role="status" className="grid gap-4 sm:grid-cols-2 sm:gap-6 roomy:grid-cols-3">
            <span className="sr-only">Finding restaurants</span>
            {Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-36 rounded-xl sm:h-80" />)}
          </div>
        ) : error ? (
          <ErrorState
            error={error}
            onRetry={() => void refetch()}
            action={filters.active > 0 && <Button variant="outline" onClick={filters.reset}>Clear filters</Button>}
          />
        ) : data.results.length === 0 ? (
          <NoResults filters={filters} profile={profile} />
        ) : (
          <>
            <ul className="grid gap-4 sm:grid-cols-2 sm:gap-6 roomy:grid-cols-3">
              {data.results.map((result) => (
                <RestaurantCard key={result.restaurant.id} result={result} dishType={dishType} showDish={page} />
              ))}
            </ul>
            {data.matching_restaurants > data.results.length &&
              (limit < MOST ? (
                <Button
                  variant="outline" size="lg" className="mt-6 border-input"
                  onClick={() => filters.set({ limit: String(Math.min(limit + PAGE, MOST)) })}
                >
                  Show more restaurants
                </Button>
              ) : (
                <p className="mt-6">Showing the first {data.results.length}. Add a filter to narrow it down.</p>
              ))}
          </>
        )}
      </div>
    </section>
  )
}

function NoResults({ filters, profile }: { filters: Filters; profile?: Profile }) {
  const searching = filters.get('query') ?? filters.get('dish')
  const hidingUnsafe = filters.get('include_unsafe') !== 'true'
  return (
    <EmptyState
      title={searching ? `No ${searching} near you right now` : 'No restaurants match that'}
      action={
        <>
          {filters.active > 0 && <Button onClick={filters.reset}>Clear filters</Button>}
          {searching && <Button variant={filters.active > 0 ? 'outline' : 'default'} asChild><Link to="/">See all restaurants</Link></Button>}
          {hidingUnsafe && (
            <Button variant="outline" onClick={() => filters.set({ include_unsafe: 'true' })}>
              Show dishes that aren't safe for me
            </Button>
          )}
          {!searching && filters.active === 0 && <Button variant="outline" asChild><Link to="/profile">Change location</Link></Button>}
        </>
      }
    >
      {searching || filters.active > 0
        ? 'Dishes that are unsafe for you are hidden unless you ask to see them.'
        : `No open restaurant delivers dishes that fit your profile to ${profile?.city ?? 'your city'} right now.`}
    </EmptyState>
  )
}
