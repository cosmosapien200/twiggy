import { cn } from 'cn'
import badge from '@/assets/badge.webp'
import wordmark from '@/assets/wordmark.webp'

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn('inline-flex items-center gap-2', className)}>
      <img src={badge} alt="" width={256} height={256} className="size-11 rounded-full border-2 border-white" />
      <img src={wordmark} alt="Twiggy" width={360} height={134} className="mt-1 h-8 w-auto" />
    </span>
  )
}

/** The hills from the mascot's artwork, where a mango band meets the page. */
export function Hills({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 1440 60" preserveAspectRatio="none" aria-hidden className={cn('pointer-events-none block h-7 w-full sm:h-12', className)}>
      <path d="M0 22C180-8 330 4 520 26s330 28 520 4 290-22 400-4v34H0Z" className="fill-primary" opacity=".55" />
      <path d="M0 40C200 14 380 22 620 42s420 14 820-10v28H0Z" className="fill-background" />
    </svg>
  )
}

/** Delivery progress: Twiggy runs along the route from stage to stage. */
export function RunProgress({ stages, reached }: { stages: string[]; reached: number }) {
  const at = ((reached + 0.5) / stages.length) * 100
  return (
    <div className="relative pt-14">
      <img
        src={badge} alt="" width={256} height={256}
        className="absolute top-0 size-13 -translate-x-1/2 rounded-full border-3 border-white shadow-md transition-[left] duration-1000 ease-out"
        style={{ left: `${at}%` }}
      />
      <ol className="grid" style={{ gridTemplateColumns: `repeat(${stages.length}, minmax(0, 1fr))` }}>
        {stages.map((stage, index) => {
          const done = index <= reached
          const current = index === reached
          return (
            <li key={stage} aria-current={current ? 'step' : undefined} className="relative flex flex-col items-center pt-7">
              {index > 0 && (
                <span aria-hidden className={cn('absolute top-2 right-1/2 h-0 w-full border-t-4', done ? 'border-ember' : 'border-dashed border-ember/35')} />
              )}
              <span aria-hidden className={cn('absolute top-0 size-5 rounded-full border-4', done ? 'border-ember bg-ember' : 'border-ember/45 bg-turmeric')} />
              <span className={cn('px-0.5 text-center text-xs leading-tight font-snug sm:text-sm', current ? 'font-bold' : 'font-medium')}>
                {stage}
                <span className="sr-only">{current ? ' (now)' : done ? ' (done)' : ' (not yet)'}</span>
              </span>
            </li>
          )
        })}
      </ol>
    </div>
  )
}
