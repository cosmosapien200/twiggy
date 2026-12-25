/** How loud a moment of sound is to our ears, from 0 (quiet) to 1. */
export function loudnessOf(samples: Float32Array) {
  let sum = 0
  for (const sample of samples) sum += sample * sample
  const decibels = 10 * Math.log10(sum / samples.length + 1e-10)
  return Math.min(1, Math.max(0, (decibels + 50) / 45))
}
