import { cn } from 'cn'
import { useEffect, useRef, type ReactNode } from 'react'
import approves from '@/assets/genie-approves.webp'
import happy from '@/assets/genie-happy.webp'
import listens from '@/assets/genie-listens.webp'
import { useGenie } from './genie-context'
import { MovingGenie } from './moving-genie'
import { Smoke } from './smoke'

export type Mood = 'listens' | 'thinks' | 'speaks' | 'approves'
const PICTURES: { mood: Mood; art: ReactNode; moves?: string }[] = [
  { mood: 'listens', art: <img src={listens} alt="" width={339} height={480} className="h-full w-auto" />, moves: 'leans-in' },
  { mood: 'thinks', art: <MovingGenie art="thinks" className="h-full w-auto" /> },
  { mood: 'speaks', art: <img src={happy} alt="" width={480} height={436} className="h-full w-auto" />, moves: 'sways' },
  { mood: 'approves', art: <img src={approves} alt="" width={341} height={480} className="h-full w-auto" />, moves: 'sways' },
]
const STILL = '(prefers-reduced-motion: reduce)'

/**
 * Genie during a spoken conversation. The smoke behind him follows whoever is speaking.
 *
 * For people who asked for less motion, only the smoke's size changes, because that shows that they
 * are heard. It doesn't drift, and nothing else moves.
 */
export function VoiceStage({ mood }: { mood: Mood }) {
  const { loudness } = useGenie()
  const canvas = useRef<HTMLCanvasElement>(null)
  const genie = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const surface = canvas.current!
    const to = surface.getContext('2d')
    if (!to) return
    const smoke = new Smoke()
    const still = matchMedia(STILL).matches
    let width = 0
    let height = 0
    let loud = 0
    let last = 0
    let frame = 0
    const draw = (time: number) => {
      const now = time / 1000
      const seconds = Math.min(0.1, now - last)
      last = now
      const target = loudness()
      loud += (target - loud) * Math.min(1, seconds * (target > loud ? 16 : 5)) // quick to rise, slow to settle
      smoke.draw(to, width, height, still ? 1 : now, still ? 0 : seconds, loud)
      if (!still) genie.current?.style.setProperty('--loud', loud.toFixed(3))
      frame = requestAnimationFrame(draw)
    }
    const observer = new ResizeObserver(() => {
      const sharp = Math.min(2, devicePixelRatio)
      width = surface.clientWidth
      height = surface.clientHeight
      surface.width = width * sharp
      surface.height = height * sharp
      to.setTransform(sharp, 0, 0, sharp, 0, 0)
    })
    observer.observe(surface)
    frame = requestAnimationFrame(draw)
    return () => {
      cancelAnimationFrame(frame)
      observer.disconnect()
    }
  }, [loudness])

  return (
    <div aria-hidden data-mood={mood} className="relative h-36 short:h-24 short:flex-1">
      <canvas ref={canvas} className="absolute inset-0 size-full" />
      <div ref={genie} className="absolute inset-0 animate-float">
        {/* All are there from the start, so one can fade into the next. A fade is fine with less motion too. */}
        {PICTURES.map(({ mood: own, art, moves }) => (
          <div
            key={own}
            className={cn(
              'absolute inset-0 flex justify-center transition-[opacity,scale] duration-250! ease-out',
              own === mood ? 'opacity-100' : 'scale-94 opacity-0 motion-reduce:scale-100',
            )}
          >
            <div className={cn('h-full origin-bottom', moves)}>{art}</div>
          </div>
        ))}
      </div>
    </div>
  )
}
