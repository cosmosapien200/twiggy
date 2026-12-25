const DEEPER = 0.84 // slower is deeper. The backend asks for faster speech, so the pace stays normal
const LAMP: [seconds: number, volume: number][] = [[0.038, 0.24], [0.074, 0.15], [0.12, 0.08]]
const LOUDNESS = 0.8 // louder would crackle

/** Turn a recorded voice into a genie's: deep, with some bass, echoing from inside his lamp. */
export function makeGenieVoice(context: BaseAudioContext, sound: AudioBuffer, to: AudioNode = context.destination) {
  const filter = (type: BiquadFilterType, frequency: number, gain = 0) => {
    const node = context.createBiquadFilter()
    node.type = type
    node.frequency.value = frequency
    node.gain.value = gain
    return node
  }
  const volume = (gain: number) => {
    const node = context.createGain()
    node.gain.value = gain
    return node
  }
  const voice = context.createBufferSource()
  voice.buffer = sound
  voice.playbackRate.value = DEEPER

  // Evens out quiet and loud words, so a whispered price can still be heard.
  const even = context.createDynamicsCompressor()
  even.threshold.value = -18
  even.ratio.value = 2.5
  even.attack.value = 0.008
  even.release.value = 0.12

  const out = volume(LOUDNESS)
  voice
    .connect(filter('highpass', 55))
    .connect(filter('lowshelf', 140, 4))
    .connect(filter('highshelf', 4500, 2))
    .connect(even)
    .connect(out)
  for (const [seconds, loud] of LAMP) {
    const wall = context.createDelay(1)
    wall.delayTime.value = seconds
    even.connect(wall).connect(volume(loud)).connect(out)
  }
  out.connect(to)
  return voice
}
