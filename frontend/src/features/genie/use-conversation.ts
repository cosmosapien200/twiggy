import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { toast } from 'sonner'
import { ApiError, messageOf, request } from '@/api/client'
import type { Transcript } from '@/api/types'
import { loudnessOf } from './loudness'
import microphone from './microphone.worklet.js?url&no-inline'
import type { Hearing } from './turn-finder'
import type { FromWorker, ToWorker } from './turn.worker'
import { useAwakeScreen } from './use-awake-screen'
import { makeWav } from './wav'

const SILENT_MS = 30_000

/** This browser can't run the models. Tap to talk still works. */
export class CantConverseError extends Error {}

export type Conversation = 'off' | 'starting' | 'listening' | 'hearing' | 'writing'

interface Talk {
  ended: boolean
  tell(message: ToWorker): void
  close(): void
}

/**
 * The microphone stays on, and each thing the user says becomes a message when they finish it.
 * Only finished turns leave the browser.
 */
export function useConversation({ hearing, onStart, onHeard }: {
  hearing: Hearing
  /** The user began to speak. */
  onStart(): void
  onHeard(text: string): void
}) {
  const [state, setState] = useState<Conversation>('off')
  const current = useRef<Talk | null>(null)
  const upload = useRef<AbortController | null>(null)
  const loud = useRef(0)
  const latest = useRef({ hearing, onStart, onHeard })
  useEffect(() => { latest.current = { hearing, onStart, onHeard } })

  const end = useCallback(() => {
    const talk = current.current
    if (!talk) return
    current.current = null
    talk.ended = true
    loud.current = 0
    upload.current?.abort()
    talk.close()
    setState('off')
  }, [])
  useEffect(() => end, [end])
  useAwakeScreen(state !== 'off') // a locked phone hides the page, which ends the conversation

  useEffect(() => {
    if (hearing === 'deaf') upload.current?.abort() // a typed message went first
    current.current?.tell({ hearing })
  }, [hearing])

  useEffect(() => {
    if (state === 'off') return
    const stop = () => { if (document.hidden) end() }
    document.addEventListener('visibilitychange', stop)
    return () => document.removeEventListener('visibilitychange', stop)
  }, [state, end])

  useEffect(() => {
    if (state !== 'listening' || hearing !== 'listen') return
    const timer = setTimeout(() => {
      end()
      toast.info('Genie stopped listening. Tap the microphone to talk again.')
    }, SILENT_MS)
    return () => clearTimeout(timer)
  }, [state, hearing, end])

  const write = useCallback(async (talk: Talk, sound: Float32Array) => {
    const controller = new AbortController()
    upload.current = controller
    setState('writing')
    try {
      const { text } = await request<Transcript>('POST', '/genie/transcripts', { body: makeWav(sound), signal: controller.signal })
      if (controller.signal.aborted) return
      talk.tell('forget')
      latest.current.onHeard(text)
    } catch (error) {
      if (controller.signal.aborted) return
      talk.tell('forget')
      if (error instanceof ApiError && error.status === 422) return // only a noise, so keep listening
      end()
      toast.error(messageOf(error))
    } finally {
      // Unless the user has carried on, which is a new state.
      if (upload.current === controller) {
        upload.current = null
        setState((now) => (now === 'writing' ? 'listening' : now))
      }
    }
  }, [end])

  /** Call it during a tap. Throws if there is no microphone, or the user doesn't allow it. */
  const start = useCallback(async () => {
    if (current.current) return
    if (typeof Worker === 'undefined' || typeof AudioWorkletNode === 'undefined') throw new CantConverseError()
    const context = new AudioContext()
    const worker = new Worker(new URL('./turn.worker.ts', import.meta.url), { type: 'module' })
    let stream: MediaStream | undefined
    let running = false
    const talk: Talk = {
      ended: false,
      tell: (message) => worker.postMessage(message),
      close: () => {
        stream?.getTracks().forEach((track) => track.stop())
        worker.terminate()
        void context.close()
      },
    }
    current.current = talk
    setState('starting')
    try {
      const ready = new Promise<void>((resolve, reject) => {
        const fail = () => {
          reject(new CantConverseError())
          if (!running || talk.ended) return
          end()
          toast.error('Genie stopped listening. Tap the microphone to try again.')
        }
        worker.onerror = fail
        worker.onmessage = ({ data }: MessageEvent<FromWorker>) => {
          if (talk.ended) return
          if (data.type === 'ready') resolve()
          else if (data.type === 'failed') fail()
          else if (data.type === 'end') void write(talk, data.sound)
          else {
            upload.current?.abort() // they weren't finished after all
            setState('hearing')
            latest.current.onStart()
          }
        }
      })
      ready.catch(() => {}) // it may fail while the browser is still asking for the microphone
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      })
      if (talk.ended) return stream.getTracks().forEach((track) => track.stop()) // cancelled meanwhile
      stream.getTracks().forEach((track) => { track.onended = end }) // unplugged
      await Promise.all([
        ready,
        context.audioWorklet.addModule(microphone).catch(() => { throw new CantConverseError() }),
      ])
      if (talk.ended) return
      const ears = new AudioWorkletNode(context, 'microphone')
      ears.port.onmessage = ({ data }: MessageEvent<Float32Array>) => {
        if (talk.ended) return
        loud.current = loudnessOf(data)
        talk.tell({ frame: data })
      }
      context.createMediaStreamSource(stream).connect(ears).connect(context.destination) // it plays nothing
      void context.resume()
      running = true
      talk.tell({ hearing: latest.current.hearing })
      setState('listening')
    } catch (error) {
      const cancelled = talk.ended
      if (current.current === talk) end()
      if (!cancelled || error instanceof CantConverseError) throw error
    }
  }, [end, write])

  /** Of the microphone, right now. */
  const loudness = useCallback(() => loud.current, [])

  return useMemo(() => ({ state, start, end, loudness }), [state, start, end, loudness])
}
