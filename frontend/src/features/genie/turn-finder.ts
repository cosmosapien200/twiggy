const FRAME_MS = 32
const frames = (ms: number) => Math.round(ms / FRAME_MS)

const SPEECH = 0.5
const QUIET = 0.35
const STARTS_AFTER = frames(130)
// While Genie speaks, his own voice may reach the microphone, so it takes more to interrupt him.
const SPEECH_OVER_GENIE = 0.8
const STARTS_OVER_GENIE_AFTER = frames(400)
// He may be heard saying "One moment…" too, so only speech that is longer than any filler counts.
const STARTS_OVER_FILLER_AFTER = frames(1200)
const KEPT_BEFORE = frames(670) // or the first word would be cut
const PAUSE = frames(320)
const LONG_PAUSE = frames(1500) // the turn is over, whatever the model thinks
const FINISHED = 0.35 // the model's own limit is 0.5, but that made short Tamil sentences wait
export const LONGEST = frames(28_000) // Sarvam takes 30 seconds

/** listen: the user's turn. guard: Genie is speaking. filler: he says a filler. deaf: he is thinking. */
export type Hearing = 'listen' | 'guard' | 'filler' | 'deaf'
const STARTS: Record<Exclude<Hearing, 'deaf'>, { chance: number; after: number }> = {
  listen: { chance: SPEECH, after: STARTS_AFTER },
  guard: { chance: SPEECH_OVER_GENIE, after: STARTS_OVER_GENIE_AFTER },
  filler: { chance: SPEECH_OVER_GENIE, after: STARTS_OVER_FILLER_AFTER },
}
export type Heard = { type: 'start' } | { type: 'end'; sound: Float32Array }

export interface Models {
  /** How likely this frame is speech, from 0 to 1. */
  isSpeech(frame: Float32Array): Promise<number>
  /** How likely the speaker has finished, from 0 to 1. */
  isFinished(sound: Float32Array): Promise<number>
}

/** Finds when the user starts and finishes speaking. Give it one frame at a time. */
export class TurnFinder {
  private hearing: Hearing = 'listen'
  private sound: Float32Array[] = []
  private speaking = false
  private kept = false // the turn has ended, but the user may still carry on with it
  private loud = 0
  private quiet = 0
  private models: Models

  constructor(models: Models) { this.models = models }

  set(hearing: Hearing) {
    if (hearing === this.hearing) return
    this.hearing = hearing
    if (!this.speaking) this.loud = 0 // what was heard of a filler must not count towards the next limit
    if (hearing === 'deaf') this.forget()
  }

  /** The turn became a message, so what comes next is a new one. */
  forget() {
    this.sound = []
    this.speaking = this.kept = false
    this.loud = this.quiet = 0
  }

  async hear(frame: Float32Array): Promise<Heard | null> {
    if (this.hearing === 'deaf') return null
    const chance = await this.models.isSpeech(frame)
    this.sound.push(frame)
    if (!this.speaking) {
      const starts = STARTS[this.hearing]
      if (!this.kept) this.sound = this.sound.slice(-KEPT_BEFORE - starts.after)
      this.loud = chance >= starts.chance ? this.loud + 1 : Math.max(0, this.loud - 1)
      if (this.loud < starts.after) return null
      this.speaking = true
      this.quiet = 0
      return { type: 'start' }
    }
    if (chance >= SPEECH) this.quiet = 0
    else if (chance < QUIET) this.quiet++
    else return null
    const tooLong = this.sound.length >= LONGEST
    const over = tooLong || this.quiet >= LONG_PAUSE
      || (this.quiet === PAUSE && await this.models.isFinished(join(this.sound)) >= FINISHED)
    if (!over) return null
    const sound = join(this.sound)
    this.speaking = false
    this.loud = 0
    this.kept = !tooLong
    if (tooLong) this.sound = []
    return { type: 'end', sound }
  }
}

function join(parts: Float32Array[]) {
  const all = new Float32Array(parts.reduce((sum, part) => sum + part.length, 0))
  let at = 0
  for (const part of parts) {
    all.set(part, at)
    at += part.length
  }
  return all
}
