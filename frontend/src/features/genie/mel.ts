/**
 * Smart Turn doesn't take sound but a picture of it: how loud 80 bands are, 100 times a second.
 * This must match Whisper's own version, WhisperFeatureExtractor in Python's transformers.
 */
const RATE = 16000
export const SAMPLES = 8 * RATE
export const BANDS = 80
export const STEPS = 800
const WINDOW = 400
const HOP = 160
const HALF = WINDOW / 2

const hann = Float64Array.from({ length: WINDOW }, (_, i) => 0.5 - 0.5 * Math.cos((2 * Math.PI * i) / WINDOW))
const cos = Float64Array.from({ length: WINDOW }, (_, i) => Math.cos((2 * Math.PI * i) / WINDOW))
const sin = Float64Array.from({ length: WINDOW }, (_, i) => Math.sin((2 * Math.PI * i) / WINDOW))

// The "Slaney" scale: even steps up to 1000 Hz, then even ratios.
const toMel = (hertz: number) => (hertz < 1000 ? (3 * hertz) / 200 : 15 + (Math.log(hertz / 1000) * 27) / Math.log(6.4))
const toHertz = (mel: number) => (mel < 15 ? (200 * mel) / 3 : 1000 * Math.exp((Math.log(6.4) * (mel - 15)) / 27))

const edges = Array.from({ length: BANDS + 2 }, (_, i) => toHertz((toMel(RATE / 2) * i) / (BANDS + 1)))
/** Which frequencies count towards each band, and how much. */
const bands = Array.from({ length: BANDS }, (_, band) => {
  const [low, middle, high] = edges.slice(band, band + 3)
  return Array.from({ length: HALF + 1 }, (_, i) => {
    const hertz = (i * RATE) / WINDOW
    const weight = Math.min((hertz - low) / (middle - low), (high - hertz) / (high - middle))
    return [i, (weight * 2) / (high - low)]
  }).filter(([, weight]) => weight > 0)
})

/** The last 8 seconds, with silence in front if there is less. */
export function makePicture(sound: Float32Array) {
  const samples = new Float64Array(SAMPLES)
  const end = sound.subarray(-SAMPLES)
  samples.set(end, SAMPLES - end.length)
  const mean = samples.reduce((sum, x) => sum + x, 0) / SAMPLES
  const scale = 1 / Math.sqrt(samples.reduce((sum, x) => sum + (x - mean) ** 2, 0) / SAMPLES + 1e-7)
  // Before the start and after the end, the sound is mirrored.
  const at = (i: number) => (samples[i < 0 ? -i : i >= SAMPLES ? 2 * SAMPLES - 2 - i : i] - mean) * scale

  const picture = new Float32Array(BANDS * STEPS)
  const even = new Float64Array(HALF + 1)
  const odd = new Float64Array(HALF + 1)
  const power = new Float64Array(HALF + 1)
  let loudest = -Infinity
  for (let step = 0; step < STEPS; step++) {
    const start = step * HOP - HALF
    // The window's two halves share their cosines and sines, which halves the work.
    even[0] = at(start) * hann[0]
    even[HALF] = at(start + HALF) * hann[HALF]
    for (let i = 1; i < HALF; i++) {
      const left = at(start + i) * hann[i]
      const right = at(start + WINDOW - i) * hann[WINDOW - i]
      even[i] = left + right
      odd[i] = left - right
    }
    for (let k = 0; k <= HALF; k++) {
      let real = 0
      let imaginary = 0
      for (let i = 0, angle = 0; i <= HALF; i++, angle = (angle + k) % WINDOW) {
        real += even[i] * cos[angle]
        imaginary += odd[i] * sin[angle]
      }
      power[k] = real * real + imaginary * imaginary
    }
    bands.forEach((weights, band) => {
      let sum = 0
      for (const [k, weight] of weights) sum += power[k] * weight
      const loud = Math.log10(Math.max(sum, 1e-10))
      picture[band * STEPS + step] = loud
      loudest = Math.max(loudest, loud)
    })
  }
  return picture.map((loud) => (Math.max(loud, loudest - 8) + 4) / 4)
}
