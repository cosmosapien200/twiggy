import { cn } from 'cn'
import { useId } from 'react'
import type { Diet } from '@/api/types'
import { DIET_MODES } from '@/lib/diet'

/** Which dishes to show. It starts from the user's profile, and never changes it. */
export function DietPicker({ value, onChange, className }: { value: Diet; onChange: (diet: Diet) => void; className?: string }) {
  const name = useId()
  return (
    <fieldset className={cn('inline-flex rounded-full border border-input bg-card p-0.5', className)}>
      <legend className="sr-only">Show dishes for this diet</legend>
      {DIET_MODES.map(({ diet, label }) => (
        <label
          key={diet}
          className="flex h-9 cursor-pointer items-center rounded-full px-3.5 font-semibold whitespace-nowrap hover:bg-secondary has-checked:bg-primary has-checked:text-primary-foreground has-focus-visible:ring-[3px] has-focus-visible:ring-ring/60"
        >
          <input type="radio" name={name} className="sr-only" checked={value === diet} onChange={() => onChange(diet)} />
          {label}
        </label>
      ))}
    </fieldset>
  )
}
