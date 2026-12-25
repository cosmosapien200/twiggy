import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { toast } from 'sonner'
import { ApiError, messageOf, requestBlob } from '@/api/client'
import { makeGenieVoice } from './genie-voice'

/** On an iPhone, "playback" is heard even with the ringer off. Other browsers don't have this. */
function setSession(type: 'playback' | 'auto') {
  const { audioSession } = navigator as { audioSession?: { type: string } }
  if (audioSession) audioSession.type = type
}

/** Genie's voice. */
export function useSpeaker() {
  const [speaking, setSpeaking] = useState(false)
  const output = useRef<AudioContext | null>(null)
  const voice = useRef<AudioBufferSourceNode | null>(null)
  const loading = useRef<AbortController | null>(null)

  const hush = useCallback(() => {
    loading.current?.abort()
    loading.current = null
    voice.current?.stop()
    voice.current = null
    setSession('auto') // or the microphone wouldn't work on an iPhone
    setSpeaking(false)
  }, [])
  useEffect(() => () => {
    hush()
    void output.current?.close()
    output.current = null
  }, [hush])

  /** Browsers only let a page make a sound later if it asked during a tap. */
  const unlock = useCallback(() => {
    output.current ??= new AudioContext()
    void output.current.resume()
  }, [])

  /** Say the latest reply in this chat. It is also on the screen, so nothing is lost if this fails. */
  const speak = useCallback(async (chatId: string) => {
    hush()
    const context = output.current
    if (!context) return
    const controller = new AbortController()
    loading.current = controller
    try {
      const file = await requestBlob('POST', `/genie/chats/${chatId}/speech`, { signal: controller.signal })
      const sound = await context.decodeAudioData(await file.arrayBuffer())
      if (controller.signal.aborted) return
      setSession('playback')
      const words = makeGenieVoice(context, sound)
      voice.current = words
      setSpeaking(true)
      await new Promise((resolve) => {
        words.onended = resolve
        words.start()
      })
    } catch (error) {
      const nothingToSay = error instanceof ApiError && error.status === 404
      if (error instanceof ApiError && !nothingToSay) toast.error(messageOf(error))
    } finally {
      if (loading.current === controller) hush()
    }
  }, [hush])

  return useMemo(() => ({ speaking, unlock, speak, hush }), [speaking, unlock, speak, hush])
}
