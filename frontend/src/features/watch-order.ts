import { useQuery } from '@tanstack/react-query'
import { useEffect } from 'react'
import { ApiError, stream } from '@/api/client'
import { isFinished, orderQuery, ordersQuery, queryClient } from '@/api/queries'
import type { Order } from '@/api/types'

const RETRY_MS = 5_000
const watched = new Map<string, { watchers: number; stop: AbortController }>()

/** Keep an order up to date until it ends. However many places show it, there is one connection. */
function watch(id: string) {
  const entry = watched.get(id) ?? { watchers: 0, stop: new AbortController() }
  if (++entry.watchers === 1) {
    watched.set(id, entry)
    void follow(id, entry.stop.signal)
  }
  return () => {
    if (--entry.watchers > 0) return
    entry.stop.abort()
    watched.delete(id)
  }
}

async function follow(id: string, signal: AbortSignal) {
  const { queryKey } = orderQuery(id)
  while (!signal.aborted) {
    try {
      for await (const order of stream<Order>('GET', `/orders/${encodeURIComponent(id)}/events`, { signal })) {
        await queryClient.cancelQueries({ queryKey }) // an older reply must not win
        if (signal.aborted) return
        queryClient.setQueryData(queryKey, order)
        if (isFinished(order)) {
          void queryClient.invalidateQueries({ queryKey: ordersQuery.queryKey })
          return
        }
      }
    } catch (error) {
      if (signal.aborted || (error instanceof ApiError && !error.isUncertain)) return
      void queryClient.invalidateQueries({ queryKey }) // so the page can say that updates stopped
    }
    await new Promise((resolve) => setTimeout(resolve, RETRY_MS))
  }
}

/** An order whose status changes on screen by itself. The server pushes each change. */
export function useOrder(id: string) {
  const query = useQuery(orderQuery(id))
  const live = query.data !== undefined && !isFinished(query.data)
  useEffect(() => (live ? watch(id) : undefined), [id, live])
  return query
}
