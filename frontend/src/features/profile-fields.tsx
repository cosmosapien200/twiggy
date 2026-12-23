import { cn } from 'cn'
import { Check } from 'lucide-react'
import { useId, useState, type ReactNode } from 'react'
import type { Allergen, Diet, Profile } from '@/api/types'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { ALLERGENS, CITIES_WITH_RESTAURANTS, DIETS, OTHER_CITIES } from '@/lib/constants'

/** Diet and allergens start empty, so that nobody skips the question by accident. */
export interface ProfileDraft {
  diet: Diet | null
  allergens: Allergen[] | null
  city: string
  address: string
  latitude: number | null
  longitude: number | null
  default_budget: string
}

export type FieldErrors = Record<string, string>
export type SetDraft = (change: Partial<ProfileDraft>) => void

export const EMPTY_DRAFT: ProfileDraft = {
  diet: null, allergens: null, city: CITIES_WITH_RESTAURANTS[0],
  address: '', latitude: null, longitude: null, default_budget: '',
}

export const toDraft = (profile: Profile): ProfileDraft => ({
  ...profile,
  address: profile.address ?? '',
  default_budget: profile.default_budget?.toString() ?? '',
})

export function checkDraft(draft: ProfileDraft): { profile?: Profile; errors: FieldErrors } {
  const errors: FieldErrors = {}
  const budget = draft.default_budget.trim()
  if (!draft.diet) errors.diet = 'Choose what you eat.'
  if (!draft.allergens) errors.allergens = 'Pick your allergies, or choose "No allergies".'
  if (budget && !/^[1-9]\d{0,5}$/.test(budget)) {
    errors.default_budget = 'Enter whole rupees, such as 300.'
  }
  if (Object.keys(errors).length || !draft.diet || !draft.allergens) return { errors }
  return {
    errors,
    profile: {
      diet: draft.diet,
      allergens: draft.allergens,
      city: draft.city,
      address: draft.address.trim() || null,
      latitude: draft.latitude,
      longitude: draft.longitude,
      default_budget: budget ? Number(budget) : null,
    },
  }
}

interface FieldsProps {
  draft: ProfileDraft
  onChange: SetDraft
  errors: FieldErrors
}

export function FieldError({ id, children }: { id: string; children?: string }) {
  return children ? <p id={id} className="text-sm font-semibold text-destructive">{children}</p> : null
}

/** Move focus to the first field with an error, once it has rendered. */
export function focusFirstError(form: HTMLFormElement) {
  setTimeout(() => form.querySelector<HTMLElement>('[aria-invalid="true"], [data-invalid] input, [data-invalid] button')?.focus())
}

export function TextField({
  label, hint, error, className, ...input
}: { label: string; hint?: string; error?: string } & React.ComponentProps<'input'>) {
  const id = useId()
  return (
    <div className={cn('space-y-1.5', className)}>
      <Label htmlFor={id} className="text-base font-semibold">{label}</Label>
      <Input
        id={id}
        className="h-11 bg-background text-base md:text-base"
        aria-invalid={error ? true : undefined}
        aria-describedby={`${error ? `${id}-error` : ''} ${hint ? `${id}-hint` : ''}`.trim() || undefined}
        {...input}
      />
      {hint && <p id={`${id}-hint`} className="text-sm text-muted-foreground">{hint}</p>}
      <FieldError id={`${id}-error`}>{error}</FieldError>
    </div>
  )
}

function Group({
  legend, hint, error, children,
}: { legend: string; hint?: string; error?: string; children: ReactNode }) {
  const id = useId()
  return (
    <fieldset
      className="space-y-2.5"
      data-invalid={error ? '' : undefined}
      aria-describedby={`${error ? `${id}-error` : ''} ${hint ? `${id}-hint` : ''}`.trim() || undefined}
    >
      <legend className="text-base font-semibold">{legend}</legend>
      {hint && <p id={`${id}-hint`} className="-mt-1.5 text-sm text-muted-foreground">{hint}</p>}
      {children}
      <FieldError id={`${id}-error`}>{error}</FieldError>
    </fieldset>
  )
}

export function DietField({ draft, onChange, errors }: FieldsProps) {
  const name = useId()
  return (
    <Group legend="What do you eat?" error={errors.diet}>
      <div className="grid grid-cols-2 gap-2 roomy:grid-cols-4">
        {(Object.keys(DIETS) as Diet[]).map((diet) => (
          <label
            key={diet}
            className="cursor-pointer rounded-lg border border-input bg-background px-3 py-2 has-checked:border-primary has-checked:bg-primary has-checked:text-primary-foreground has-focus-visible:ring-[3px] has-focus-visible:ring-ring/50"
          >
            <input
              type="radio" name={name} value={diet} className="sr-only"
              checked={draft.diet === diet} onChange={() => onChange({ diet })}
            />
            <span className="block font-semibold">{DIETS[diet].label}</span>
            <span className="block text-sm leading-tight opacity-85">{DIETS[diet].hint}</span>
          </label>
        ))}
      </div>
    </Group>
  )
}

export function AllergensField({ draft, onChange, errors }: FieldsProps) {
  const chosen = draft.allergens ?? []
  const toggle = (allergen: Allergen) => {
    const next = chosen.includes(allergen)
      ? chosen.filter((item) => item !== allergen)
      : [...chosen, allergen]
    // Unticking the last one isn't the same as saying "none".
    onChange({ allergens: next.length ? next : null })
  }
  return (
    <Group
      legend="Any allergies?"
      hint="We tag every dish that has, or might have, one of these."
      error={errors.allergens}
    >
      <div className="flex flex-wrap gap-2">
        <Chip pressed={draft.allergens?.length === 0} onClick={() => onChange({ allergens: [] })}>
          No allergies
        </Chip>
        {(Object.keys(ALLERGENS) as Allergen[]).map((allergen) => (
          <Chip key={allergen} pressed={chosen.includes(allergen)} onClick={() => toggle(allergen)}>
            {ALLERGENS[allergen]}
          </Chip>
        ))}
      </div>
    </Group>
  )
}

export function Chip({
  pressed, children, className, ...props
}: { pressed: boolean } & React.ComponentProps<'button'>) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      className={cn(
        'inline-flex h-10 items-center gap-1.5 rounded-full border px-3.5 font-medium whitespace-nowrap outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50',
        pressed
          ? 'border-primary bg-primary text-primary-foreground'
          : 'border-input bg-background hover:bg-secondary',
        className,
      )}
      {...props}
    >
      {pressed && <Check className="size-4" aria-hidden />}
      {children}
    </button>
  )
}

export function CityField({ draft, onChange, errors }: FieldsProps) {
  const id = useId()
  const empty = OTHER_CITIES.includes(draft.city)
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id} className="text-base font-semibold">Where are you?</Label>
      <select
        id={id}
        className="h-11 w-full rounded-md border border-input bg-background px-3 text-base outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
        value={draft.city}
        aria-invalid={errors.city ? true : undefined}
        aria-describedby={`${id}-note`}
        // A pinned location belongs to the old city.
        onChange={(event) => onChange({ city: event.target.value, latitude: null, longitude: null })}
      >
        <optgroup label="Restaurants available">
          {CITIES_WITH_RESTAURANTS.map((city) => <option key={city}>{city}</option>)}
        </optgroup>
        <optgroup label="No restaurants yet">
          {OTHER_CITIES.map((city) => <option key={city}>{city}</option>)}
        </optgroup>
      </select>
      <div id={`${id}-note`}>
        {empty && <p className="text-sm font-semibold">There are no restaurants in {draft.city} yet. Pick another city to try Twiggy.</p>}
        <FieldError id={`${id}-error`}>{errors.city}</FieldError>
      </div>
    </div>
  )
}

export function AddressFields({ draft, onChange, errors }: FieldsProps) {
  const [status, setStatus] = useState<'idle' | 'finding' | 'failed'>('idle')
  const pinned = draft.latitude !== null

  const findMe = () => {
    if (!('geolocation' in navigator)) return setStatus('failed')
    setStatus('finding')
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        onChange({ latitude: coords.latitude, longitude: coords.longitude })
        setStatus('idle')
      },
      () => setStatus('failed'),
      { timeout: 10_000 },
    )
  }

  return (
    <div className="space-y-4">
      <TextField
        label="Delivery address"
        placeholder="Flat, street, landmark"
        autoComplete="street-address"
        maxLength={500}
        value={draft.address}
        error={errors.address}
        onChange={(event) => onChange({ address: event.target.value })}
      />
      <div className="space-y-2">
        <p>
          {pinned
            ? 'Distances and fees are measured from your pinned location.'
            : `Distances and fees are measured from the centre of ${draft.city}.`}
        </p>
        <Button
          type="button" variant="outline" size="lg" disabled={status === 'finding'}
          onClick={pinned ? () => onChange({ latitude: null, longitude: null }) : findMe}
        >
          {pinned ? 'Use the city centre' : status === 'finding' ? 'Finding you…' : 'Pin my current location'}
        </Button>
        {!pinned && <p className="text-sm text-muted-foreground">Only pin it if you're in {draft.city} now. Restaurants too far away can't deliver.</p>}
        <div role="status">
          {status === 'failed' && <p className="text-sm font-semibold">We couldn't get your location. We'll keep using the city centre.</p>}
        </div>
        <FieldError id="location-error">{errors.latitude ?? errors.longitude}</FieldError>
      </div>
    </div>
  )
}

export function BudgetField({ draft, onChange, errors }: FieldsProps) {
  return (
    <TextField
      label="Usual budget per order (₹)"
      hint="Optional. We'll tell you at checkout if a bill goes over it."
      inputMode="numeric"
      placeholder="300"
      value={draft.default_budget}
      error={errors.default_budget}
      onChange={(event) => onChange({ default_budget: event.target.value })}
    />
  )
}
