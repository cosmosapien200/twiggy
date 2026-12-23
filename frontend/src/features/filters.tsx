import { SlidersHorizontal } from 'lucide-react'
import { useEffect, useId, useRef, useState } from 'react'
import { useSearchParams } from 'react-router'
import { useProfile } from '@/api/queries'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import { Slider } from '@/components/ui/slider'
import { Switch } from '@/components/ui/switch'
import { DietPicker } from '@/features/diet-picker'
import { Chip } from '@/features/profile-fields'
import { CUISINES } from '@/lib/constants'
import { readDiet } from '@/lib/diet'
import { rupees } from '@/lib/format'

// The address bar holds the filters, under the API's own names, so a search can be shared.
const FILTERS = [
  'query', 'dish', 'cuisine', 'diet', 'min_rating', 'min_spice', 'max_spice', 'max_total',
  'max_eta_minutes', 'include_closed', 'include_unsafe', 'sort_by', 'limit',
] as const
type Filter = (typeof FILTERS)[number]
const NARROWING = FILTERS.filter((name) => !['query', 'dish', 'sort_by', 'limit'].includes(name))
type Change = Partial<Record<Filter, string | null>>

export const PAGE = 12
export const MOST = 50 // the API's limit

export function useFilters() {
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
  // The API sorts by rating and lists 10 unless told otherwise. Here, nearest comes first.
  const query = new URLSearchParams({ sort_by: 'distance', limit: String(PAGE) })
  for (const name of FILTERS) {
    const value = get(name)
    if (value) query.set(name, value)
  }
  const active = NARROWING.filter(get).length
  const reset = () => set(Object.fromEntries(NARROWING.map((name) => [name, null])))
  return { get, set, reset, query: query.toString(), active }
}
export type Filters = ReturnType<typeof useFilters>


const QUICK: { label: string; name: Filter; value: string }[] = [
  { label: 'Under 30 min', name: 'max_eta_minutes', value: '30' },
  { label: 'Rated 4.0+', name: 'min_rating', value: '4' },
  { label: 'Under ₹250', name: 'max_total', value: '250' },
]

/** The most used filters as chips, and the rest in a panel. */
export function FilterBar({ filters, budget }: { filters: Filters; budget?: number | null }) {
  return (
    <div className="-mx-4 scroll-row items-center gap-2 px-4 py-1 *:shrink-0 sm:mx-0 sm:flex-wrap sm:overflow-visible sm:px-0">
      <Sheet>
        <SheetTrigger asChild>
          <Button variant="outline" size="lg" className="rounded-full border-input px-4 text-base font-medium">
            <SlidersHorizontal aria-hidden /> Filters{filters.active > 0 && ` (${filters.active})`}
          </Button>
        </SheetTrigger>
        <SheetContent className="gap-0 overflow-y-auto">
          <SheetHeader>
            <SheetTitle className="text-2xl font-wide">Filters</SheetTitle>
            <SheetDescription>Results update as you change these.</SheetDescription>
          </SheetHeader>
          <div className="px-4 pb-8"><FilterFields filters={filters} budget={budget} /></div>
        </SheetContent>
      </Sheet>
      <DietFilter filters={filters} />
      {QUICK.map(({ label, name, value }) => {
        const pressed = filters.get(name) === value
        return (
          <Chip key={name} pressed={pressed} onClick={() => filters.set({ [name]: pressed ? null : value })}>
            {label}
          </Chip>
        )
      })}
      <div className="sm:ml-auto"><SortSelect filters={filters} /></div>
    </div>
  )
}

function DietFilter({ filters }: { filters: Filters }) {
  const { data: profile } = useProfile()
  if (!profile) return null
  return (
    <DietPicker
      value={readDiet(filters.get('diet')) ?? profile.diet}
      onChange={(diet) => filters.set({ diet: diet === profile.diet ? null : diet })}
    />
  )
}

/** Commits on Enter and, if `live`, after a pause in typing or on leaving the field. */
export function useDebouncedInput(value: string, commit: (value: string) => void, live = true) {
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
      if (live) timer.current = setTimeout(() => latest.current(), 400)
    },
    onBlur: () => live && flush(),
    onKeyDown: (event: React.KeyboardEvent) => event.key === 'Enter' && flush(),
  }
}

export function SortSelect({ filters }: { filters: Filters }) {
  const id = useId()
  return (
    <>
      <label htmlFor={id} className="sr-only">Sort by</label>
      <select
        id={id}
        className="h-10 rounded-full border border-input bg-background px-3 font-medium outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
        value={filters.get('sort_by') ?? 'distance'}
        onChange={(event) => filters.set({ sort_by: event.target.value === 'distance' ? null : event.target.value })}
      >
        <option value="distance">Nearest</option>
        <option value="rating">Best rated</option>
        <option value="eta">Fastest</option>
        <option value="price">Cheapest</option>
      </select>
    </>
  )
}

export function FilterFields({ filters, budget }: { filters: Filters; budget?: number | null }) {
  const total = useDebouncedInput(filters.get('max_total') ?? '', (max_total) => filters.set({ max_total }))
  const id = useId()
  const min = Number(filters.get('min_spice') ?? 0)
  const max = Number(filters.get('max_spice') ?? 5)
  return (
    <div className="space-y-6">
      <div className="space-y-1.5">
        <p className="text-base leading-none font-semibold">Diet</p>
        <DietFilter filters={filters} />
      </div>
      <SelectField
        filters={filters} name="cuisine" label="Cuisine"
        options={[['', 'Any cuisine'], ...CUISINES.map((name): [string, string] => [name, name])]}
      />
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
          onClick={filters.reset}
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

