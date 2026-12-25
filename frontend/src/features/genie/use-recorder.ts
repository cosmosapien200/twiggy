import { useCallback, useEffect, useRef, useState } from 'react'

const MAX_SECONDS = 28 // Sarvam takes 30
const TYPES = ['audio/webm', 'audio/mp4', 'audio/ogg']
const BITS_PER_SECOND = 32_000 // plenty for speech, and quick to send

interface Recording {
  keep: boolean
  ended: boolean
  end?: () => void
}

/** Browsers only allow the microphone over HTTPS, or on localhost. */
export const canRecord = () =>
  typeof MediaRecorder !== 'undefined' && navigator.mediaDevices?.getUserMedia !== undefined

/** One recording at a time. It is thrown away if the component goes. */
export function useRecorder(onRecorded: (recording: Blob) => void) {
  const [state, setState] = useState<'off' | 'starting' | 'recording'>('off')
  const [seconds, setSeconds] = useState(0)
  const current = useRef<Recording | null>(null)
  const latest = useRef(onRecorded)
  useEffect(() => { latest.current = onRecorded })

  const end = useCallback((keep: boolean) => {
    const recording = current.current
    if (!recording) return
    current.current = null
    recording.keep = keep
    recording.ended = true
    recording.end?.()
    setState('off')
  }, [])
  useEffect(() => () => end(false), [end])

  useEffect(() => {
    if (state !== 'recording') return
    const started = Date.now()
    const timer = setInterval(() => {
      const passed = Math.floor((Date.now() - started) / 1000)
      setSeconds(passed)
      if (passed >= MAX_SECONDS) end(true)
    }, 250)
    return () => clearInterval(timer)
  }, [state, end])

  /** Throws if there is no microphone, or the user doesn't allow it. */
  const start = useCallback(async () => {
    if (current.current) return
    const recording: Recording = { keep: false, ended: false }
    current.current = recording
    setSeconds(0)
    setState('starting')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true },
      })
      const release = () => stream.getTracks().forEach((track) => track.stop())
      if (recording.ended) return release() // cancelled while the browser was asking
      const recorder = new MediaRecorder(stream, {
        mimeType: TYPES.find((type) => MediaRecorder.isTypeSupported(type)),
        audioBitsPerSecond: BITS_PER_SECOND,
      })
      const parts: Blob[] = []
      recorder.ondataavailable = ({ data }) => parts.push(data)
      recorder.onstop = () => {
        release()
        if (recording.keep) latest.current(new Blob(parts, { type: recorder.mimeType }))
        else if (!recording.ended) end(false) // the microphone was unplugged
      }
      recording.end = () => { if (recorder.state !== 'inactive') recorder.stop() }
      recorder.start()
      setState('recording')
    } catch (error) {
      if (current.current === recording) end(false)
      throw error
    }
  }, [end])

  return { state, seconds, start, finish: () => end(true), cancel: () => end(false) }
}
