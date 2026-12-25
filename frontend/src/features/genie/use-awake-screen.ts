import { useEffect } from 'react'

/** Keeps a phone from dimming and locking while it is on. Some browsers can't, or refuse when the battery is low. */
export function useAwakeScreen(on: boolean) {
  useEffect(() => {
    if (!on || !('wakeLock' in navigator)) return
    const lock = navigator.wakeLock.request('screen').catch(() => null)
    return () => void lock.then((held) => held?.release()).catch(() => {})
  }, [on])
}
