import { DishRail } from '@/features/dish-rail'
import { useFilters } from '@/features/filters'
import { RestaurantList } from '@/features/restaurant-list'

/** Restaurants for one dish picture, or for something typed in the search box. */
export function SearchPage() {
  const filters = useFilters()
  const dish = filters.get('dish')
  const query = filters.get('query')
  const title = dish ? `${dish} near you` : query ? `Results for “${query}”` : 'All restaurants'
  return (
    <div className="mx-auto max-w-[80rem] space-y-8 px-4 py-6 sm:px-6">
      <title>{`${title} · Twiggy`}</title>
      <DishRail selected={dish} />
      <RestaurantList filters={filters} title={title} page />
    </div>
  )
}
