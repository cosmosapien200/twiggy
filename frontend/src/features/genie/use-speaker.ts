import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { toast } from 'sonner'
import { ApiError, messageOf, requestBlob } from '@/api/client'
import { Fillers, fillerFor, findLanguage, type Filler, type Language } from './fillers'
import { makeGenieVoice } from './genie-voice'
import { loudnessOf } from './loudness'

const SILENCE_MS = 1000 // before Genie says that he is thinking

/** On an iPhone, "playback" is heard even with the ringer off. Other browsers don't have this. */
function setSession(type: 'playback' | 'auto') {
  const { audioSession } = navigator as { audioSession?: { type: string } }
  if (audioSession) audioSession.type = type
}

interface Options {
  /** With the microphone on, an iPhone must stay in the mode that allows both. */
  microphone?: boolean
}

/** Genie's voice: his replies, and what he says while he works on them. */
export function useSpeaker() {
  const [speaking, setSpeaking] = useState(false)
  const [filling, setFilling] = useState(false)
  const output = useRef<AudioContext | null>(null)
  const meter = useRef<AnalyserNode | null>(null) // all of his voice goes through it
  const voice = useRef<AudioBufferSourceNode | null>(null)
  const loading = useRef<AbortController | null>(null)
  const [fillers] = useState(() => new Fillers())
  const silence = useRef<{ language: Language; microphone: boolean; timer: ReturnType<typeof setTimeout> } | null>(null)
  const filler = useRef<{ stop(): void; over: Promise<void> } | null>(null)

  const endSilence = useCallback(() => {
    clearTimeout(silence.current?.timer)
    silence.current = null
  }, [])

  const hush = useCallback(() => {
    endSilence()
    loading.current?.abort()
    loading.current = null
    filler.current?.stop()
    voice.current?.stop()
    voice.current = null
    setSession('auto') // or the microphone wouldn't work on an iPhone
    setSpeaking(false)
  }, [endSilence])
  useEffect(() => () => {
    hush()
    void output.current?.close()
    output.current = null
  }, [hush])

  /** Browsers only let a page make a sound later if it asked during a tap. */
  const unlock = useCallback(() => {
    if (!output.current) {
      output.current = new AudioContext()
      meter.current = output.current.createAnalyser()
      meter.current.fftSize = 1024
      meter.current.connect(output.current.destination)
    }
    void output.current.resume()
    fillers.load(output.current)
  }, [fillers])

  /** Say one, if the user is still waiting and hasn't heard one yet. */
  const fill = useCallback((kind: Filler) => {
    const context = output.current
    if (!silence.current || !context) return
    const { language, microphone } = silence.current
    endSilence()
    const clip = fillers.pick(kind, language)
    if (!clip) return
    if (!microphone) setSession('playback')
    const words = makeGenieVoice(context, clip.sound, meter.current!)
    const over = new Promise<void>((resolve) => { words.onended = () => resolve() }).then(() => {
      filler.current = null
      setFilling(false)
    })
    filler.current = { stop: () => words.stop(), over }
    setFilling(true)
    words.start()
  }, [endSilence, fillers])

  /** The user has just said this. Until Genie answers aloud, he may say one filler. */
  const fillSilence = useCallback((said: string, { microphone = false }: Options = {}) => {
    endSilence()
    const timer = setTimeout(() => fill('thinking'), SILENCE_MS)
    silence.current = { language: findLanguage(said), microphone, timer }
  }, [endSilence, fill])

  /** Genie started to use a tool. */
  const step = useCallback((tool: string) => {
    const kind = fillerFor(tool)
    if (kind) fill(kind)
  }, [fill])

  /**
   * Say the latest reply in this chat. It is also on the screen, so nothing is lost if this fails.
   * Returns false if it was cut short.
   */
  const speak = useCallback(async (chatId: string, { microphone = false }: Options = {}) => {
    const context = output.current
    if (!context) return true
    loading.current?.abort()
    const controller = new AbortController()
    const { signal } = controller
    loading.current = controller
    setSpeaking(true) // the user can already stop it
    try {
      const file = await requestBlob('POST', `/genie/chats/${chatId}/speech`, { signal })
      const sound = await context.decodeAudioData(await file.arrayBuffer())
      if (signal.aborted) return false
      endSilence()
      await filler.current?.over
      if (signal.aborted) return false
      if (!microphone) setSession('playback')
      const words = makeGenieVoice(context, sound, meter.current!)
      voice.current = words
      await new Promise((resolve) => {
        words.onended = resolve
        words.start()
      })
    } catch (error) {
      const nothingToSay = error instanceof ApiError && error.status === 404
      if (error instanceof ApiError && !nothingToSay) toast.error(messageOf(error))
    }
    if (signal.aborted) return false
    hush()
    return true
  }, [hush, endSilence])

  /** Of his voice, right now. */
  const loudness = useCallback(() => {
    if (!meter.current) return 0
    const samples = new Float32Array(meter.current.fftSize)
    meter.current.getFloatTimeDomainData(samples)
    return loudnessOf(samples)
  }, [])

  return useMemo(
    () => ({ speaking, filling, unlock, fillSilence, step, speak, hush, loudness }),
    [speaking, filling, unlock, fillSilence, step, speak, hush, loudness],
  )
}
