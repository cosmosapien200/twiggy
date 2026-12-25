/** A sound file that every service can read: 16 kHz, one channel, 16 bits. */
export function makeWav(sound: Float32Array) {
  const file = new DataView(new ArrayBuffer(44 + sound.length * 2))
  const write = (at: number, text: string) => [...text].forEach((letter, i) => file.setUint8(at + i, letter.charCodeAt(0)))
  write(0, 'RIFF')
  file.setUint32(4, 36 + sound.length * 2, true)
  write(8, 'WAVEfmt ')
  file.setUint32(16, 16, true)
  file.setUint16(20, 1, true)
  file.setUint16(22, 1, true)
  file.setUint32(24, 16000, true)
  file.setUint32(28, 32000, true)
  file.setUint16(32, 2, true)
  file.setUint16(34, 16, true)
  write(36, 'data')
  file.setUint32(40, sound.length * 2, true)
  sound.forEach((x, i) => file.setInt16(44 + i * 2, Math.max(-1, Math.min(1, x)) * 0x7fff, true))
  return new Blob([file.buffer], { type: 'audio/wav' })
}
