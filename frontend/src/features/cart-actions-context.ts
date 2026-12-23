import { createContext, use } from 'react'
import type { CartItem, Dish } from '@/api/types'
import type { Question } from './confirm-dialog'

export type DishToAdd = Pick<Dish, 'id' | 'name' | 'unsafe_reason'>

/** Each change resolves to whether the cart changed. Errors are shown, not thrown. */
export interface CartActions {
  add(dish: DishToAdd): Promise<boolean>
  setQuantity(item: Pick<CartItem, 'dish_id' | 'name'>, quantity: number): Promise<boolean>
  remove(item: Pick<CartItem, 'dish_id'>): Promise<boolean>
  confirmAgain(
    item: Pick<CartItem, 'dish_id' | 'name' | 'quantity'>,
    warning: string,
  ): Promise<boolean>
  /** Empty the cart at one restaurant. */
  clear(restaurant: { id: string; name: string }): Promise<void>
  ask(question: Question): Promise<boolean>
}

export const CartActionsContext = createContext<
  (CartActions & { busyDishes: ReadonlySet<string> }) | null
>(null)

export function useCartActions() {
  const actions = use(CartActionsContext)
  if (!actions) throw new Error('useCartActions needs a CartActionsProvider')
  return actions
}
