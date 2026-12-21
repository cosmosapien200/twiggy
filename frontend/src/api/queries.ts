import {
  keepPreviousData,
  QueryClient,
  queryOptions,
  useQuery,
} from '@tanstack/react-query'
import { onSessionChange } from '@/lib/session'
import { ApiError, request } from './client'
import type { Cart, Menu, Order, Profile, SearchOutput, User } from './types'

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60_000,
      // The hosted database has limited hours, so only refetch where a screen asks for it.
      refetchOnWindowFocus: false,
      retry: (failures, error) =>
        failures < 1 && error instanceof ApiError && error.isUncertain,
    },
  },
})

// One user's data must never be shown to the next.
onSessionChange(() => queryClient.clear())

export const cartQuery = queryOptions({
  queryKey: ['cart'],
  queryFn: ({ signal }) => request<Cart>('GET', '/cart', { signal }),
  staleTime: 5_000,
  refetchOnWindowFocus: true, // it may have changed in another tab
})

export const profileQuery = queryOptions({
  queryKey: ['profile'],
  queryFn: ({ signal }) => request<Profile>('GET', '/profile', { signal }),
})

export const userQuery = queryOptions({
  queryKey: ['me'],
  queryFn: ({ signal }) => request<User>('GET', '/auth/me', { signal }),
  staleTime: Infinity,
})

export const ordersQuery = queryOptions({
  queryKey: ['orders'],
  queryFn: ({ signal }) => request<Order[]>('GET', '/orders', { signal }),
  staleTime: 0,
})

export const isFinished = (order: Order) =>
  order.status === 'DELIVERED' || order.status === 'CANCELLED'

export const orderQuery = (id: string) =>
  queryOptions({
    queryKey: ['order', id],
    queryFn: ({ signal }) =>
      request<Order>('GET', `/orders/${encodeURIComponent(id)}`, { signal }),
    staleTime: 0,
    // The only polling in the app. It stops when the order ends or the tab is hidden.
    refetchInterval: ({ state }) => (state.data && !isFinished(state.data) ? 5_000 : false),
    refetchIntervalInBackground: false,
    refetchOnWindowFocus: ({ state }) => !state.data || !isFinished(state.data),
  })

export const useCart = () => useQuery(cartQuery)
export const useProfile = () => useQuery(profileQuery)

export const useMenu = (id: string) =>
  useQuery({
    queryKey: ['menu', id],
    queryFn: ({ signal }) =>
      request<Menu>('GET', `/restaurants/${encodeURIComponent(id)}/menu`, { signal }),
  })

export const useSearch = (params: string) =>
  useQuery({
    queryKey: ['search', params],
    queryFn: ({ signal }) => request<SearchOutput>('GET', `/restaurants?${params}`, { signal }),
    placeholderData: keepPreviousData,
  })

export async function setCart(cart: Cart) {
  await queryClient.cancelQueries({ queryKey: cartQuery.queryKey }) // an older reply must not win
  queryClient.setQueryData(cartQuery.queryKey, cart)
}

export const refreshCart = () => queryClient.fetchQuery({ ...cartQuery, staleTime: 0 })

/** What is safe, the distances and the fees all depend on the profile. */
export function saveProfile(profile: Profile) {
  queryClient.setQueryData(profileQuery.queryKey, profile)
  queryClient.removeQueries({ queryKey: ['search'] })
  queryClient.removeQueries({ queryKey: ['menu'] })
}
