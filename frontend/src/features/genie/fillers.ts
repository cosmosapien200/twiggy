/** Short things that Genie says while he works, so there is never a long silence. */
const files = import.meta.glob<string>('@/assets/voice/fillers/*.mp3', { query: '?url&no-inline', import: 'default', eager: true })

export type Filler = 'searching' | 'preparing' | 'thinking'
export type Language = 'en' | 'hi' | 'ta'

/** By the tool's name, never by what the user said. Other tools have none, so he just thinks. */
const STEPS = new Map<string, Filler>([
  ['search_restaurants', 'searching'],
  ['get_menu', 'searching'],
  ['add_to_cart', 'preparing'],
  ['update_cart_item', 'preparing'],
  ['preview_order', 'preparing'],
])
export const fillerFor = (tool: string) => STEPS.get(tool)

/** By its script, like find_language in the backend's speech.py. */
export function findLanguage(text: string): Language {
  if (/[\u0900-\u097f]/.test(text)) return 'hi'
  return /[\u0b80-\u0bff]/.test(text) ? 'ta' : 'en'
}

/** The clips are made by backend/evals/fillers.py, and named like searching-hi-1. */
export class Fillers {
  private sounds = new Map<string, AudioBuffer>()
  private loading = false
  private last = ''

  /** A clip that doesn't load is never said. */
  load(context: BaseAudioContext) {
    if (this.loading) return
    this.loading = true
    for (const [path, url] of Object.entries(files)) {
      const name = path.split('/').at(-1)!.replace('.mp3', '')
      void fetch(url)
        .then((file) => file.arrayBuffer())
        .then((bytes) => context.decodeAudioData(bytes))
        .then((sound) => { this.sounds.set(name, sound) }, () => {})
    }
  }

  /** Never the same one twice in a row. */
  pick(filler: Filler, language: Language) {
    const names = [...this.sounds.keys()].filter((name) => name.startsWith(`${filler}-${language}-`) && name !== this.last)
    if (names.length === 0) return null
    this.last = names[Math.floor(Math.random() * names.length)]
    return { name: this.last, sound: this.sounds.get(this.last)! }
  }
}
