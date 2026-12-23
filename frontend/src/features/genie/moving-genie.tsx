import blinks from '@/assets/genie-blinks.webp'
import blinksStill from '@/assets/genie-blinks-still.webp'
import thinks from '@/assets/genie-thinks.webp'
import thinksStill from '@/assets/genie-thinks-still.webp'

const ART = {
  blinks: { moving: blinks, still: blinksStill, width: 207, height: 240 },
  thinks: { moving: thinks, still: thinksStill, width: 144, height: 200 },
}

/** An animated Genie, or a still one for people who asked their device for less motion. */
export function MovingGenie({ art, className }: { art: keyof typeof ART; className?: string }) {
  const { moving, still, width, height } = ART[art]
  return (
    <picture className="contents">
      <source media="(prefers-reduced-motion: reduce)" srcSet={still} />
      <img src={moving} alt="" width={width} height={height} className={className} />
    </picture>
  )
}
