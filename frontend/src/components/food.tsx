import { cn } from 'cn'
import { TriangleAlert } from 'lucide-react'
import type { FoodType } from '@/api/types'

const FOOD_TYPES: Record<FoodType, { label: string; color: string }> = {
  veg: { label: 'Veg', color: 'text-leaf' },
  egg: { label: 'Contains egg', color: 'text-egg' },
  nonveg: { label: 'Non-veg', color: 'text-nonveg' },
}

/** The square mark printed on Indian food labels. The shapes differ, not only the colours. */
export function FoodMark({ type, className }: { type: FoodType; className?: string }) {
  const { label, color } = FOOD_TYPES[type]
  return (
    <svg viewBox="0 0 16 16" role="img" aria-label={label} className={cn('size-4 shrink-0', color, className)}>
      <title>{label}</title>
      <rect x="1" y="1" width="14" height="14" rx="2" fill="none" stroke="currentColor" strokeWidth="1.8" />
      {type === 'veg' && <circle cx="8" cy="8" r="3.6" fill="currentColor" />}
      {type === 'egg' && <ellipse cx="8" cy="8" rx="2.6" ry="3.6" fill="none" stroke="currentColor" strokeWidth="1.8" />}
      {type === 'nonveg' && <path d="M8 4.200 12 11.500H4Z" fill="currentColor" />}
    </svg>
  )
}

/** Goes on every unsafe dish, wherever food is shown, always with the reason. */
export function UnsafeTag({ reason, className }: { reason: string; className?: string }) {
  return (
    <p className={cn('flex flex-wrap items-center gap-x-2 gap-y-1 text-sm font-semibold text-unsafe', className)}>
      <span className="inline-flex items-center gap-1 rounded-sm bg-unsafe px-1.5 py-0.5 font-bold text-white">
        <TriangleAlert className="size-3.5" aria-hidden /> Unsafe
      </span>
      <span>{reason}</span>
    </p>
  )
}

const SPICE = ['Not spicy', 'Mild', 'Medium', 'Hot', 'Extra hot', 'Hottest']

export function Spice({ level }: { level: number }) {
  if (level === 0) return <span>Not spicy</span>
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className="inline-flex gap-0.5" aria-hidden>
        {[1, 2, 3, 4, 5].map((step) => (
          <span
            key={step}
            className={cn('h-2.5 w-1 rounded-full', step <= level ? 'bg-foreground' : 'bg-border')}
          />
        ))}
      </span>
      {SPICE[level]}
      <span className="sr-only">, spice {level} of 5</span>
    </span>
  )
}
