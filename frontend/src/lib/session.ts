import { useSyncExternalStore } from 'react'

const KEY = 'twiggy.token'

interface Session {
  token: string | null
  expired: boolean // ended by the server, not by the user
}

let session: Session = { token: localStorage.getItem(KEY), expired: false }
const listeners = new Set<() => void>()

function update(next: Session) {
  session = next
  listeners.forEach((listener) => listener())
}

export const getToken = () => session.token

export function startSession(token: string) {
  localStorage.setItem(KEY, token)
  update({ token, expired: false })
}

/** The server refused this token. A late reply about an older token must not end a new session. */
export function endSession(token: string) {
  if (token !== session.token) return
  localStorage.removeItem(KEY)
  update({ token: null, expired: true })
}

export function forgetSession() {
  localStorage.removeItem(KEY)
  update({ token: null, expired: false })
}

export function onSessionChange(listener: () => void) {
  listeners.add(listener)
  return () => void listeners.delete(listener)
}

export const useSession = () => useSyncExternalStore(onSessionChange, () => session)

// Logging in or out in one tab applies to the others.
window.addEventListener('storage', (event) => {
  if (event.key === KEY || event.key === null) {
    update({ token: localStorage.getItem(KEY), expired: false })
  }
})
