import { useSyncExternalStore } from 'react'

// Tailwind's lg. From here on, Genie sits beside the page instead of covering it.
const query = window.matchMedia?.('(min-width: 64rem)')

export const useWide = () =>
  useSyncExternalStore(
    (listener) => {
      query?.addEventListener('change', listener)
      return () => query?.removeEventListener('change', listener)
    },
    () => query?.matches ?? true,
  )
