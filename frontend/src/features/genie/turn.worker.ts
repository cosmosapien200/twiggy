import * as ort from 'onnxruntime-web/wasm'
import wasm from 'onnxruntime-web/ort-wasm-simd-threaded.wasm?url'
import silero from '@/assets/voice/silero.onnx?url'
import smartTurn from '@/assets/voice/smart-turn.onnx?url'
import { BANDS, makePicture, STEPS } from './mel'
import { TurnFinder, type Heard, type Hearing } from './turn-finder'

export type ToWorker = { frame: Float32Array } | { hearing: Hearing } | 'forget'
export type FromWorker = { type: 'ready' } | { type: 'failed' } | Heard

ort.env.wasm.wasmPaths = { wasm }
ort.env.wasm.numThreads = 1 // more needs special headers on the whole site

const tell = (message: FromWorker) => self.postMessage(message)
const CONTEXT = 64 // Silero wants the end of the last frame in front of each one

async function start() {
  const ears = await ort.InferenceSession.create(silero)
  // Four times bigger, so listening doesn't wait for it. Until it is here, or if it fails, a long
  // pause ends the turn.
  let judge: ort.InferenceSession | null = null
  void ort.InferenceSession.create(smartTurn).then((session) => { judge = session }, () => {})

  const rate = new ort.Tensor('int64', [16000n], [])
  let state: ort.Tensor = new ort.Tensor('float32', new Float32Array(256), [2, 1, 128])
  let last = new Float32Array(CONTEXT)
  return new TurnFinder({
    async isSpeech(frame) {
      const input = new Float32Array(CONTEXT + frame.length)
      input.set(last)
      input.set(frame, CONTEXT)
      last = frame.slice(-CONTEXT)
      const result = await ears.run({ input: new ort.Tensor('float32', input, [1, input.length]), state, sr: rate })
      state = result.stateN
      return result.output.data[0] as number
    },
    async isFinished(sound) {
      if (!judge) return 0
      const picture = new ort.Tensor('float32', makePicture(sound), [1, BANDS, STEPS])
      return (await judge.run({ input_features: picture })).logits.data[0] as number
    },
  })
}

const starting = start()
starting.then(() => tell({ type: 'ready' }), () => tell({ type: 'failed' }))

// One at a time and in order, or the frames would get mixed up.
let queue: Promise<unknown> = starting
self.onmessage = ({ data }: MessageEvent<ToWorker>) => {
  queue = queue.then(async () => {
    const finder = await starting
    if (data === 'forget') finder.forget()
    else if ('hearing' in data) finder.set(data.hearing)
    else {
      const heard = await finder.hear(data.frame)
      if (heard) tell(heard)
    }
  }).catch(() => tell({ type: 'failed' }))
}
