import {
  keepPreviousData,
  QueryClient,
  queryOptions,
  useQuery,
} from '@tanstack/react-query'
import { onSessionChange } from '@/lib/session'
import { ApiError, request } from './client'
import type { Cart, Chat, DishType, Menu, Order, Profile, SearchOutput, User } from './types'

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

/** One cart for each restaurant, the last changed first. */
export const cartsQuery = queryOptions({
  queryKey: ['carts'],
  queryFn: ({ signal }) => request<Cart[]>('GET', '/carts', { signal }),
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
    refetchOnWindowFocus: ({ state }) => !state.data || !isFinished(state.data),
  })

/** The latest chat with Genie, or null if there hasn't been one. */
export const chatQuery = queryOptions({
  queryKey: ['genie'],
  queryFn: ({ signal }) => request<Chat | null>('GET', '/genie/chat', { signal }),
  staleTime: Infinity, // replies are added to it as they arrive
  // Only after a reload in the middle of a reply, which the server is still saving.
  refetchInterval: ({ state }) => (state.data?.is_replying ? 1_500 : false),
})

export const useCarts = () => useQuery(cartsQuery)
export const cartAt = (carts: Cart[] | undefined, restaurantId: string | undefined) =>
  carts?.find((cart) => cart.restaurant.id === restaurantId)
export const useProfile = () => useQuery(profileQuery)

export const menuQuery = (id: string) =>
  queryOptions({
    queryKey: ['menu', id],
    queryFn: ({ signal }) =>
      request<Menu>('GET', `/restaurants/${encodeURIComponent(id)}/menu`, { signal }),
  })
export const useMenu = (id: string) => useQuery(menuQuery(id))

/** Only kinds of dish this user can order now, so none of them leads to an empty page. */
export const useDishTypes = () =>
  useQuery({
    queryKey: ['search', 'dish-types'], // like search, it depends on the profile
    queryFn: ({ signal }) => request<DishType[]>('GET', '/restaurants/dish-types', { signal }),
    staleTime: 5 * 60_000,
  })

export const useSearch = (params: string) =>
  useQuery({
    queryKey: ['search', params],
    queryFn: ({ signal }) => request<SearchOutput>('GET', `/restaurants?${params}`, { signal }),
    placeholderData: keepPreviousData,
  })

export async function setCarts(carts: Cart[]) {
  await queryClient.cancelQueries({ queryKey: cartsQuery.queryKey }) // an older reply must not win
  queryClient.setQueryData(cartsQuery.queryKey, (shown) => {
    // Keep the order on screen, or a cart would jump to the top while someone changes it.
    const place = (cart: Cart) => shown?.findIndex(({ restaurant }) => restaurant.id === cart.restaurant.id) ?? -1
    return carts.toSorted((a, b) => place(a) - place(b))
  })
}

export const refreshCarts = () => queryClient.fetchQuery({ ...cartsQuery, staleTime: 0 })

/** What is safe, the distances and the fees all depend on the profile. */
export function saveProfile(profile: Profile) {
  queryClient.setQueryData(profileQuery.queryKey, profile)
  queryClient.removeQueries({ queryKey: ['search'] })
  queryClient.removeQueries({ queryKey: ['menu'] })
}
