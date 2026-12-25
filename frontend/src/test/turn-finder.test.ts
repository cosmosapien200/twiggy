import { LONGEST, TurnFinder, type Heard } from '@/features/genie/turn-finder'

const FRAME_MS = 32

/** Each frame holds how likely it is to be speech, so no model is needed. */
function listenTo(finished: number[] = []) {
  const asked: number[] = []
  const finder = new TurnFinder({
    isSpeech: async (frame) => frame[0],
    isFinished: async (sound) => { asked.push(sound.length); return finished.shift() ?? 0 },
  })
  const hear = async (chance: number, ms: number) => {
    const events: Heard[] = []
    for (let passed = 0; passed < ms; passed += FRAME_MS) {
      const heard = await finder.hear(new Float32Array(512).fill(chance))
      if (heard) events.push(heard)
    }
    return events.map(({ type }) => type)
  }
  return { finder, hear, asked }
}

test('a finished sentence ends at a short pause', async () => {
  const { hear, asked } = listenTo([0.9])
  expect(await hear(0, 2000)).toEqual([])
  expect(await hear(0.9, 1000)).toEqual(['start'])
  expect(await hear(0, 350)).toEqual(['end'])
  expect(asked).toHaveLength(1)
})

test('an unfinished one waits for the rest, but not forever', async () => {
  const { hear } = listenTo([0.1, 0.1])
  await hear(0.9, 1000)
  expect(await hear(0, 1000)).toEqual([])
  expect(await hear(0.9, 500)).toEqual([])
  expect(await hear(0, 1600)).toEqual(['end'])
})

test('carrying on after the end adds to the same turn, until it became a message', async () => {
  const { finder, hear, asked } = listenTo([0.9, 0.9, 0.9])
  await hear(0.9, 1000)
  await hear(0, 350)
  expect(await hear(0.9, 1000)).toEqual(['start'])
  expect(await hear(0, 350)).toEqual(['end'])
  finder.forget()
  await hear(0.9, 1000)
  await hear(0, 350)
  expect(asked[1]).toBeGreaterThan(asked[0] * 1.8)
  expect(asked[2]).toBeLessThan(asked[0] * 1.2)
})

test('a click is not speech, and interrupting Genie takes more', async () => {
  const { finder, hear } = listenTo()
  expect(await hear(0.9, 64)).toEqual([])
  await hear(0, 500)
  finder.set('guard')
  expect(await hear(0.7, 2000)).toEqual([]) // his own voice, coming back quietly
  expect(await hear(0.95, 300)).toEqual([])
  expect(await hear(0.95, 200)).toEqual(['start'])
})

test('a filler is never taken for the user, but talking over it is', async () => {
  const { finder, hear } = listenTo()
  finder.set('filler')
  expect(await hear(0.95, 900)).toEqual([]) // the longest one, heard loud and clear
  finder.set('guard')
  expect(await hear(0.95, 350)).toEqual([]) // it doesn't count towards interrupting the reply
  await hear(0, 1000)
  finder.set('filler')
  expect(await hear(0.95, 1300)).toEqual(['start'])
})

test('nothing said while Genie thinks is kept', async () => {
  const { finder, hear } = listenTo([0.9])
  await hear(0.9, 1000)
  finder.set('deaf')
  expect(await hear(0.9, 2000)).toEqual([])
  finder.set('listen')
  expect(await hear(0, 2000)).toEqual([])
})

test('a very long turn is cut before Sarvam refuses it', async () => {
  const { finder } = listenTo()
  let sound: Float32Array | undefined
  for (let i = 0; i < LONGEST * 1.5 && !sound; i++) {
    const heard = await finder.hear(new Float32Array(512).fill(0.9))
    if (heard?.type === 'end') sound = heard.sound
  }
  expect(sound!.length / 16000).toBeCloseTo(28, 0)
})
