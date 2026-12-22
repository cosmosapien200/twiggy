import { cn } from 'cn'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { useDishTypes } from '@/api/queries'
import { DishArt } from '@/components/dish-art'
import { Skeleton } from '@/components/ui/skeleton'
import { plural } from '@/lib/format'

/** A row of round dish pictures. Each leads to the restaurants near you that sell it. */
export function DishRail({ selected }: { selected?: string | null }) {
  const { data: types, isPending } = useDishTypes()
  const row = useRef<HTMLUListElement>(null)
  const [ends, setEnds] = useState({ left: true, right: true })

  useEffect(() => {
    const list = row.current
    if (!list) return
    const measure = () =>
      setEnds({
        left: list.scrollLeft < 4,
        right: list.scrollLeft + list.clientWidth > list.scrollWidth - 4,
      })
    // Bring the chosen dish into view without moving the page itself.
    const chosen = list.querySelector<HTMLElement>('[aria-current]')
    if (chosen) list.scrollLeft = chosen.offsetLeft - list.clientWidth / 2 + chosen.clientWidth / 2
    measure()
    list.addEventListener('scroll', measure, { passive: true })
    window.addEventListener('resize', measure)
    return () => {
      list.removeEventListener('scroll', measure)
      window.removeEventListener('resize', measure)
    }
  }, [types, selected])

  // The page works without it, so a failure here isn't worth interrupting anyone for.
  if (!isPending && !types?.length) return null

  const move = (direction: number) =>
    row.current?.scrollBy({ left: direction * row.current.clientWidth * 0.8, behavior: 'smooth' })
  const arrow = 'absolute top-10 z-10 hidden size-11 place-items-center rounded-full border border-input bg-card shadow-md outline-none hover:bg-secondary focus-visible:ring-[3px] focus-visible:ring-ring/60 md:grid'
  return (
    <section aria-labelledby="craving">
      <h2 id="craving" className="text-2xl font-wide sm:text-3xl">What are you craving?</h2>
      <div className="relative mt-3">
        {!ends.left && <button type="button" aria-label="Earlier dishes" className={cn(arrow, '-left-4')} onClick={() => move(-1)}><ChevronLeft aria-hidden /></button>}
        {!ends.right && <button type="button" aria-label="More dishes" className={cn(arrow, '-right-4')} onClick={() => move(1)}><ChevronRight aria-hidden /></button>}
        <ul ref={row} className="relative -mx-4 scroll-row gap-2 px-4 py-2 sm:-mx-6 sm:gap-4 sm:px-6 md:mx-0 md:px-1">
          {isPending
            ? Array.from({ length: 8 }, (_, i) => <li key={i} className="shrink-0"><Skeleton className="size-22 rounded-full sm:size-30" /></li>)
            : types!.map(({ name, restaurants }) => {
              const current = selected?.toLowerCase() === name.toLowerCase()
              return (
                <li key={name} className="shrink-0">
                  <Link
                    to={`/search?${new URLSearchParams({ dish: name })}`}
                    aria-current={current ? 'true' : undefined}
                    className="group block w-22 rounded-lg text-center sm:w-30"
                  >
                    <DishArt
                      name={name}
                      className={cn(
                        'size-22 rounded-full border-4 shadow-md shadow-ember/15 transition-transform duration-300 group-hover:-rotate-6 group-hover:scale-108 sm:size-30',
                        current ? 'border-ember' : 'border-card',
                      )}
                    />
                    <span className={cn('mt-1.5 block text-[0.95rem] leading-tight', current ? 'font-bold underline underline-offset-4' : 'font-medium')}>{name}</span>
                    <span className="sr-only">, {plural(restaurants, 'restaurant')}</span>
                  </Link>
                </li>
              )
            })}
        </ul>
      </div>
    </section>
  )
}
