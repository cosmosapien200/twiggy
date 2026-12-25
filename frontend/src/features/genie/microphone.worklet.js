/* global AudioWorkletProcessor, registerProcessor, sampleRate */
// Runs on the browser's audio thread. Passes on the microphone's sound at 16 kHz, as the models want it.
const FRAME = 512
const RATE = 16000

class Microphone extends AudioWorkletProcessor {
  frame = new Float32Array(FRAME)
  filled = 0
  sum = 0
  count = 0
  passed = 0

  process([[samples]]) {
    for (const sample of samples ?? []) {
      this.sum += sample
      this.count++
      this.passed += RATE
      if (this.passed < sampleRate) continue
      this.passed -= sampleRate
      this.frame[this.filled++] = this.sum / this.count
      this.sum = this.count = 0
      if (this.filled < FRAME) continue
      this.port.postMessage(this.frame, [this.frame.buffer])
      this.frame = new Float32Array(FRAME)
      this.filled = 0
    }
    return true
  }
}
registerProcessor('microphone', Microphone)
