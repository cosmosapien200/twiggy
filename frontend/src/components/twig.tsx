import { cn } from 'cn'

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn('inline-flex items-center gap-1 text-[1.7rem] font-wide', className)}>
      <svg viewBox="0 0 20 26" className="h-[1.05em] w-auto" aria-hidden>
        <path d="M10 25V6" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
        <g fill="currentColor">
          <path d="M10 19c0-5 3-8 9-8 0 5-3 8-9 8Z" />
          <path d="M10 14c0-5-3-8-9-8 0 5 3 8 9 8Z" />
          <path d="M10 8.500C10 5 11.500 2.500 14.500 1.500c.6 3.300-.9 6-4.500 7Z" />
        </g>
      </svg>
      <span className="translate-y-[0.06em]">twiggy</span>
    </span>
  )
}

/** Delivery progress as a twig: a leaf opens at each stage the order reaches. */
export function TwigProgress({ stages, reached }: { stages: string[]; reached: number }) {
  return (
    <ol className="grid" style={{ gridTemplateColumns: `repeat(${stages.length}, minmax(0, 1fr))` }}>
      {stages.map((stage, index) => {
        const done = index <= reached
        const current = index === reached
        return (
          <li key={stage} aria-current={current ? 'step' : undefined} className="relative flex flex-col items-center">
            <span
              aria-hidden
              className={cn(
                'absolute top-12 h-1 rounded-full',
                done ? 'bg-primary' : 'bg-primary/20',
                index === 0 ? 'right-1/2 w-0' : 'right-1/2 w-full',
              )}
            />
            <svg viewBox="0 0 40 56" className="relative h-24 w-16" aria-hidden>
              <path
                d={index % 2 ? 'M20 29C8 29 3 40 4 53 17 53 23 42 20 29Z' : 'M20 29C32 29 37 18 36 5 23 5 17 16 20 29Z'}
                className={cn(
                  'origin-center transition-all duration-700 ease-out',
                  done ? 'scale-100 fill-primary' : 'scale-[0.55] fill-primary/20',
                )}
              />
              <circle cx="20" cy="29" r={current ? 5 : 3.500} className={done ? 'fill-primary' : 'fill-[#d9a93f]'} />
              {current && <circle cx="20" cy="29" r="2" className="fill-turmeric" />}
            </svg>
            <span
              className={cn(
                'px-0.5 text-center text-xs leading-tight font-snug sm:text-sm',
                current ? 'font-bold' : done ? 'font-medium' : 'text-foreground/70',
              )}
            >
              {stage}
              <span className="sr-only">{current ? ' (now)' : done ? ' (done)' : ' (not yet)'}</span>
            </span>
          </li>
        )
      })}
    </ol>
  )
}
