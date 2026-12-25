/** Smoke from Genie's lamp: ribbons and little stars, like those in his pictures. */
const RIBBONS = [
  { color: '255, 222, 130', waves: 2.3, speed: 1.6, shift: 4, thick: 1 },
  { color: '255, 197, 46', waves: 1.3, speed: 1.1, shift: 0, thick: 1.2 },
  { color: '245, 138, 11', waves: 1.8, speed: -0.8, shift: 2, thick: 0.8 },
  { color: '255, 208, 84', waves: 1.6, speed: -1.3, shift: 5.2, thick: 0.7 },
  { color: '214, 112, 12', waves: 2.1, speed: 0.9, shift: 1.1, thick: 0.45 },
]
const STEPS = 48
const STAR_SECONDS = 1.3
const STARS_A_SECOND = 9

interface Star { x: number; y: number; size: number; age: number }

export class Smoke {
  private stars: Star[] = []

  /** seconds is the time since the last frame, or 0 for no stars. loud goes from 0 to 1. */
  draw(to: CanvasRenderingContext2D, width: number, height: number, now: number, seconds: number, loud: number) {
    to.clearRect(0, 0, width, height)
    for (const ribbon of RIBBONS) this.drawRibbon(to, width, height, now, loud, ribbon)
    this.drawStars(to, width, height, seconds, loud)
  }

  private drawRibbon(
    to: CanvasRenderingContext2D, width: number, height: number, now: number, loud: number,
    { color, waves, speed, shift, thick }: (typeof RIBBONS)[number],
  ) {
    const edge = (side: 1 | -1) => (step: number) => {
      const x = step / STEPS
      const taper = Math.sin(Math.PI * x) ** 1.4 // thin at both ends, like his swirls
      const angle = x * waves * 2 * Math.PI + now * speed + shift
      const middle = height * (0.56 + (0.1 + 0.24 * loud) * taper * (Math.sin(angle) + 0.35 * Math.sin(angle * 2.1 - now)))
      const half = height * (0.026 + 0.045 * loud) * thick * taper * (0.75 + 0.25 * Math.sin(angle * 0.7 + now))
      return [x * width, middle + side * half] as const
    }
    const steps = Array.from({ length: STEPS + 1 }, (_, step) => step)
    const fade = to.createLinearGradient(0, 0, width, 0)
    fade.addColorStop(0, `rgba(${color}, 0)`)
    fade.addColorStop(0.25, `rgba(${color}, 0.85)`)
    fade.addColorStop(0.75, `rgba(${color}, 0.85)`)
    fade.addColorStop(1, `rgba(${color}, 0)`)
    to.fillStyle = fade
    to.beginPath()
    for (const [x, y] of [...steps.map(edge(-1)), ...steps.reverse().map(edge(1))]) to.lineTo(x, y)
    to.fill()
  }

  private drawStars(to: CanvasRenderingContext2D, width: number, height: number, seconds: number, loud: number) {
    if (loud > 0.25 && Math.random() < STARS_A_SECOND * loud * seconds) {
      const side = Math.random() < 0.5 ? 0.12 : 0.62 // beside Genie, who is in the middle
      this.stars.push({ x: (side + Math.random() * 0.26) * width, y: (0.45 + Math.random() * 0.3) * height, size: 4 + Math.random() * 5, age: 0 })
    }
    this.stars = this.stars.filter((star) => (star.age += seconds) < STAR_SECONDS)
    to.fillStyle = '#f7a80c'
    for (const { x, y, size, age } of this.stars) {
      const life = age / STAR_SECONDS
      const reach = size * Math.sin(Math.PI * life)
      const top = y - life * height * 0.35
      to.beginPath()
      to.moveTo(x, top - reach)
      to.quadraticCurveTo(x, top, x + reach * 0.75, top)
      to.quadraticCurveTo(x, top, x, top + reach)
      to.quadraticCurveTo(x, top, x - reach * 0.75, top)
      to.quadraticCurveTo(x, top, x, top - reach)
      to.fill()
    }
  }
}
