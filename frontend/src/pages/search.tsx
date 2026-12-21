import { cn } from 'cn'
import { Search, SlidersHorizontal } from 'lucide-react'
import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router'
import { useProfile, useSearch } from '@/api/queries'
import type { Profile, SearchResult } from '@/api/types'
import { EmptyState, ErrorState, Loading } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import { Slider } from '@/components/ui/slider'
import { Switch } from '@/components/ui/switch'
import { CartAside } from '@/features/cart-contents'
import { DishRow, Rating } from '@/features/dish-row'
import { Chip } from '@/features/profile-fields'
import { CUISINES, DIETS } from '@/lib/constants'
import { allergenList, plural, rupees } from '@/lib/format'

// The address bar holds the filters, under the API's own names, so a search can be shared.
const FILTERS = [
  'query', 'cuisine', 'veg_only', 'min_rating', 'min_spice', 'max_spice', 'max_total',
  'max_eta_minutes', 'include_closed', 'include_unsafe', 'sort_by', 'limit',
] as const
type Filter = (typeof FILTERS)[number]
type Change = Partial<Record<Filter, string | null>>

const PAGE = 10
const MOST = 50 // the API's limit

function useFilters() {
  const [params, setParams] = useSearchParams()
  const get = (name: Filter) => params.get(name)?.trim() || null
  const set = (change: Change) =>
    setParams(
      (old) => {
        const next = new URLSearchParams(old)
        if (!('limit' in change)) next.delete('limit') // new filters start from the top again
        for (const [name, value] of Object.entries(change)) {
          if (value) next.set(name, value)
          else next.delete(name)
        }
        return next
      },
      { replace: true, preventScrollReset: true },
    )
  const query = new URLSearchParams()
  for (const name of FILTERS) {
    const value = get(name)
    if (value) query.set(name, value)
  }
  const active = [...query.keys()].filter((name) => !['query', 'sort_by', 'limit'].includes(name)).length
  return { get, set, query: query.toString(), active, clear: () => setParams({}, { replace: true, preventScrollReset: true }) }
}
type Filters = ReturnType<typeof useFilters>

export function SearchPage() {
  const filters = useFilters()
  const { data: profile } = useProfile()
  const { data, error, isPending, isPlaceholderData, refetch } = useSearch(filters.query)
  const limit = Number(filters.get('limit')) || PAGE
  const cuisine = filters.get('cuisine')

  return (
    <>
      <title>Find food · Twiggy</title>
      <div className="bg-turmeric pt-2 pb-6">
        <div className="mx-auto max-w-[88rem] space-y-4 px-4 sm:px-6">
          <h1 className="sr-only">Find food</h1>
          <SearchBox filters={filters} />
          {profile && <SafetyLine profile={profile} />}
        </div>
      </div>
      <div className="mx-auto grid max-w-[88rem] gap-x-10 px-4 py-6 sm:px-6 lg:grid-cols-[15rem_minmax(0,1fr)] xl:grid-cols-[15rem_minmax(0,1fr)_20rem]">
        <aside aria-label="Filters" className="hidden lg:block">
          <div className="sticky top-22"><FilterFields filters={filters} budget={profile?.default_budget} /></div>
        </aside>
        <section aria-label="Results" className="min-w-0">
          <div className="-mx-4 flex gap-2 overflow-x-auto [scrollbar-width:none] px-4 py-1 sm:-mx-6 sm:px-6 lg:mx-0 lg:flex-wrap lg:px-0" role="group" aria-label="Cuisine">
            {CUISINES.map((name) => {
              const pressed = cuisine?.toLowerCase() === name.toLowerCase()
              return (
                <Chip key={name} pressed={pressed} onClick={() => filters.set({ cuisine: pressed ? null : name })}>
                  {name}
                </Chip>
              )
            })}
          </div>
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
            <p role="status" className="font-semibold">
              {data && (data.matching_restaurants === 0 ? 'No matches' : plural(data.matching_restaurants, 'restaurant'))}
            </p>
            <div className="flex items-center gap-2">
              <SortSelect filters={filters} />
              <Sheet>
                <SheetTrigger asChild>
                  <Button variant="outline" size="lg" className="border-input lg:hidden">
                    <SlidersHorizontal aria-hidden /> Filters{filters.active > 0 && ` (${filters.active})`}
                  </Button>
                </SheetTrigger>
                <SheetContent side="bottom" className="max-h-[88dvh] gap-0 overflow-y-auto rounded-t-xl lg:hidden">
                  <SheetHeader>
                    <SheetTitle className="text-xl font-bold">Filters</SheetTitle>
                    <SheetDescription>Results update as you change these.</SheetDescription>
                  </SheetHeader>
                  <div className="px-4 pb-8"><FilterFields filters={filters} budget={profile?.default_budget} /></div>
                </SheetContent>
              </Sheet>
            </div>
          </div>

          <div className={cn('mt-3 transition-opacity', isPlaceholderData && 'opacity-50')} aria-busy={isPlaceholderData || isPending}>
            {isPending ? (
              <Loading label="Finding food" />
            ) : error ? (
              <ErrorState
                error={error}
                onRetry={() => void refetch()}
                action={filters.query && <Button variant="outline" onClick={filters.clear}>Clear search and filters</Button>}
              />
            ) : data.results.length === 0 ? (
              <NoResults filters={filters} profile={profile} />
            ) : (
              <>
                {data.results.map((result) => <Result key={result.restaurant.id} result={result} />)}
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
        <CartAside />
      </div>
    </>
  )
}

/** Reminds people what every result was checked against, and where to change it. */
function SafetyLine({ profile }: { profile: Profile }) {
  const diet = profile.diet === 'nonveg' ? null : DIETS[profile.diet].label.toLowerCase()
  const allergens = allergenList(profile.allergens)
  return (
    <p className="text-pretty">
      {diet && <>Showing <strong>{diet}</strong> dishes</>}
      {allergens && <>{diet ? ', checked' : 'Checking every dish'} for <strong>{allergens}</strong></>}
      {!diet && !allergens && 'Showing every dish'}
      , delivered in <strong>{profile.city}</strong>.{' '}
      <Link to="/profile" className="font-bold whitespace-nowrap underline underline-offset-4">Change</Link>
    </p>
  )
}

/** Commits after a pause in typing, on Enter, or on leaving the field. */
function useDebouncedInput(value: string, commit: (value: string) => void) {
  const input = useRef<HTMLInputElement>(null)
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)
  useEffect(() => {
    // While someone is typing, what they type wins over the address bar.
    if (input.current && input.current !== document.activeElement) input.current.value = value
  }, [value])
  useEffect(() => () => clearTimeout(timer.current), [])

  const flush = () => {
    clearTimeout(timer.current)
    const next = input.current?.value.trim() ?? ''
    if (next !== value && input.current?.validity.valid) commit(next)
  }
  const latest = useRef(flush)
  useEffect(() => {
    latest.current = flush // the timer may outlive the render that started it
  })
  return {
    ref: input,
    defaultValue: value,
    onChange: () => {
      clearTimeout(timer.current)
      timer.current = setTimeout(() => latest.current(), 400)
    },
    onBlur: flush,
    onKeyDown: (event: React.KeyboardEvent) => event.key === 'Enter' && flush(),
  }
}

function SearchBox({ filters }: { filters: Filters }) {
  const id = useId()
  const field = useDebouncedInput(filters.get('query') ?? '', (query) => filters.set({ query }))
  return (
    <search className="relative block max-w-3xl">
      <label htmlFor={id} className="sr-only">Search for a dish or restaurant</label>
      <Search className="pointer-events-none absolute top-1/2 left-4 size-6 -translate-y-1/2" aria-hidden />
      <input
        id={id} type="search" maxLength={100} placeholder="Biryani, dosa, a restaurant…"
        className="h-14 w-full rounded-xl bg-background pr-4 pl-13 text-xl font-medium outline-none placeholder:text-muted-foreground focus-visible:ring-[3px] focus-visible:ring-primary"
        {...field}
      />
    </search>
  )
}

function SortSelect({ filters }: { filters: Filters }) {
  const id = useId()
  return (
    <>
      <label htmlFor={id} className="sr-only">Sort by</label>
      <select
        id={id}
        className="h-10 rounded-md border border-input bg-background px-3 font-medium outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
        value={filters.get('sort_by') ?? 'rating'}
        onChange={(event) => filters.set({ sort_by: event.target.value === 'rating' ? null : event.target.value })}
      >
        <option value="rating">Best rated</option>
        <option value="eta">Fastest</option>
        <option value="price">Cheapest</option>
      </select>
    </>
  )
}

function FilterFields({ filters, budget }: { filters: Filters; budget?: number | null }) {
  const total = useDebouncedInput(filters.get('max_total') ?? '', (max_total) => filters.set({ max_total }))
  const id = useId()
  const min = Number(filters.get('min_spice') ?? 0)
  const max = Number(filters.get('max_spice') ?? 5)
  return (
    <div className="space-y-6">
      <SwitchField filters={filters} name="veg_only" label="Vegetarian only" />
      <div className="space-y-1.5">
        <Label htmlFor={id} className="text-base font-semibold">Most to pay (₹)</Label>
        <input
          id={id} inputMode="numeric" pattern="[1-9][0-9]{0,5}" placeholder="Any price"
          aria-describedby={`${id}-hint`}
          className="h-10 w-full rounded-md border border-input px-3 outline-none invalid:border-destructive focus-visible:ring-[3px] focus-visible:ring-ring/50"
          {...total}
        />
        <p id={`${id}-hint`} className="text-sm text-muted-foreground">Whole rupees for one portion, delivered.</p>
        {budget && filters.get('max_total') !== String(budget) && (
          <button
            type="button" className="rounded-sm font-semibold underline underline-offset-4 outline-none focus-visible:ring-[3px]"
            onClick={() => filters.set({ max_total: String(budget) })}
          >
            Use my budget, {rupees(budget)}
          </button>
        )}
      </div>
      <SelectField
        filters={filters} name="max_eta_minutes" label="Delivered within"
        options={[['', 'Any time'], ['20', '20 minutes'], ['30', '30 minutes'], ['45', '45 minutes']]}
      />
      <SelectField
        filters={filters} name="min_rating" label="Restaurant rating"
        options={[['', 'Any rating'], ['3.5', '3.5 and up'], ['4', '4.0 and up'], ['4.5', '4.5 and up']]}
      />
      <div className="space-y-3">
        <p className="flex justify-between text-base leading-none">
          <span className="font-semibold">Spice</span>
          <span>{min === 0 && max === 5 ? 'Any' : min === max ? `Level ${min}` : `${min} to ${max}`}</span>
        </p>
        <SpiceSlider min={min} max={max} filters={filters} />
        <p className="flex justify-between text-sm text-muted-foreground" aria-hidden><span>Not spicy</span><span>Hottest</span></p>
      </div>
      <SwitchField filters={filters} name="include_closed" label="Include closed restaurants" />
      <SwitchField
        filters={filters} name="include_unsafe" label="Show dishes that aren't safe for me"
        hint="They're tagged in red, and we ask before adding one."
      />
      {filters.active > 0 && (
        <Button
          variant="outline" size="lg" className="border-input"
          onClick={() => filters.set(Object.fromEntries(FILTERS.filter((name) => name !== 'query' && name !== 'sort_by').map((name) => [name, null])))}
        >
          Clear filters
        </Button>
      )}
    </div>
  )
}

function SpiceSlider({ min, max, filters }: { min: number; max: number; filters: Filters }) {
  const [dragged, setDragged] = useState<number[] | null>(null) // until it is let go
  return (
    <Slider
      min={0} max={5} step={1} value={dragged ?? [min, max]} thumbLabels={['Least spicy', 'Most spicy']}
      onValueChange={setDragged}
      onValueCommit={([low, high]) => {
        setDragged(null)
        filters.set({ min_spice: low > 0 ? String(low) : null, max_spice: high < 5 ? String(high) : null })
      }}
    />
  )
}

function SwitchField({
  filters, name, label, hint,
}: { filters: Filters; name: Filter; label: string; hint?: string }) {
  const id = useId()
  return (
    <div>
      <div className="flex items-center justify-between gap-3">
        <Label htmlFor={id} className="text-base leading-snug font-semibold">{label}</Label>
        <Switch
          id={id} checked={filters.get(name) === 'true'} aria-describedby={hint ? `${id}-hint` : undefined}
          onCheckedChange={(on) => filters.set({ [name]: on ? 'true' : null })}
        />
      </div>
      {hint && <p id={`${id}-hint`} className="mt-1 text-sm text-muted-foreground">{hint}</p>}
    </div>
  )
}

function SelectField({
  filters, name, label, options,
}: { filters: Filters; name: Filter; label: string; options: [string, string][] }) {
  const id = useId()
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id} className="text-base font-semibold">{label}</Label>
      <select
        id={id}
        className="h-10 w-full rounded-md border border-input bg-background px-3 outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
        value={filters.get(name) ?? ''}
        onChange={(event) => filters.set({ [name]: event.target.value })}
      >
        {options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
      </select>
    </div>
  )
}

function Result({ result: { restaurant, dishes, matching_dishes } }: { result: SearchResult }) {
  const more = matching_dishes - dishes.length
  const menu = `/restaurants/${restaurant.id}`
  const { search } = useLocation() // so the menu can link back to this same search
  return (
    <article className="border-b-2 border-foreground/80 py-6 last-of-type:border-0">
      <header className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h2 className="text-2xl font-wide">
          <Link to={menu} state={{ search }} className="underline-offset-4 hover:underline">{restaurant.name}</Link>
        </h2>
        <RestaurantFacts restaurant={restaurant} />
      </header>
      <ul className="mt-2 divide-y">
        {dishes.map((dish) => <DishRow key={dish.id} dish={dish} total={dish.total} restaurant={restaurant} />)}
      </ul>
      <Link to={menu} state={{ search }} className="mt-2 inline-block font-bold underline underline-offset-4">
        {more > 0 ? `${more} more matching, see the full menu` : 'See the full menu'}
        <span className="sr-only"> of {restaurant.name}</span>
      </Link>
    </article>
  )
}

function deliveryText(fee: number | null) {
  if (fee === null) return 'Too far to deliver'
  return fee === 0 ? 'Free delivery' : `${rupees(fee)} delivery fee`
}

export function RestaurantFacts({ restaurant, children }: { restaurant: SearchResult['restaurant']; children?: ReactNode }) {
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

function NoResults({ filters, profile }: { filters: Filters; profile?: Profile }) {
  const place = profile?.latitude != null ? 'your pinned location' : (profile?.city ?? 'your city')
  const hidingUnsafe = filters.get('include_unsafe') !== 'true'
  return (
    <EmptyState
      title="Nothing matches that"
      action={
        <>
          {filters.query && <Button onClick={filters.clear}>Clear search and filters</Button>}
          {hidingUnsafe && (
            <Button variant="outline" onClick={() => filters.set({ include_unsafe: 'true' })}>
              Show dishes that aren't safe for me
            </Button>
          )}
          {!filters.query && <Button variant="outline" asChild><Link to="/profile">Change location</Link></Button>}
        </>
      }
    >
      {filters.query
        ? 'Try fewer filters or a shorter search. Dishes that are unsafe for you are hidden unless you ask to see them.'
        : `No open restaurant delivers dishes that fit your profile to ${place} right now.`}
    </EmptyState>
  )
}
