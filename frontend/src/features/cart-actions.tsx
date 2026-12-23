import { useCallback, useMemo, useRef, useState, type ReactNode } from 'react'
import { toast } from 'sonner'
import { ApiError, messageOf, request } from '@/api/client'
import { cartsQuery, queryClient, setCarts } from '@/api/queries'
import type { Cart, CartItem } from '@/api/types'
import { CartActionsContext, type CartActions, type DishToAdd } from './cart-actions-context'
import { ConfirmDialog, type Question } from './confirm-dialog'

/**
 * Every change to the cart goes through here, so no screen can add an unsafe dish without the
 * popup. `accept_warning` is only ever sent with text the user has just agreed to.
 */
export function CartActionsProvider({ children }: { children: ReactNode }) {
  const [question, setQuestion] = useState<Question | null>(null)
  const answer = useRef<((yes: boolean) => void) | null>(null)
  const [busyDishes, setBusyDishes] = useState<ReadonlySet<string>>(new Set())
  const busy = useRef(new Set<string>())

  const ask = useCallback(
    (next: Question) =>
      new Promise<boolean>((resolve) => {
        answer.current?.(false)
        answer.current = resolve
        setQuestion(next)
      }),
    [],
  )

  const reply = (yes: boolean) => {
    setQuestion(null)
    answer.current?.(yes)
    answer.current = null
  }

  const actions = useMemo<CartActions>(() => {
    const askUnsafe = (dishName: string, warning: string, inCart = false) =>
      ask({ kind: 'unsafe', dishName, warning, inCart })

    /** Send a change. If the API reports a warning the user hasn't seen, ask and send it again. */
    async function sendWithWarning(
      send: (acceptWarning?: string) => Promise<Cart[]>,
      dishName: string,
      inCart: boolean,
      accepted?: string,
    ): Promise<Cart[] | null> {
      for (;;) {
        try {
          return await send(accepted)
        } catch (error) {
          if (!(error instanceof ApiError) || !error.unsafe) throw error
          const { warning } = error.unsafe
          if (!(await askUnsafe(dishName, warning, inCart))) return null
          accepted = warning
        }
      }
    }

    /** Run one change per dish at a time, and show what went wrong. */
    async function change(dishId: string, run: () => Promise<Cart[] | null>): Promise<boolean> {
      if (busy.current.has(dishId)) return false
      busy.current.add(dishId)
      setBusyDishes(new Set(busy.current))
      try {
        const carts = await run()
        if (carts) await setCarts(carts)
        return carts !== null
      } catch (error) {
        toast.error(messageOf(error))
        void queryClient.invalidateQueries({ queryKey: cartsQuery.queryKey })
        // A refusal means the screen is out of date: the restaurant may have closed, for example.
        if (error instanceof ApiError && error.status === 409) {
          void queryClient.invalidateQueries({ queryKey: ['menu'] })
          void queryClient.invalidateQueries({ queryKey: ['search'] })
        }
        return false
      } finally {
        busy.current.delete(dishId)
        setBusyDishes(new Set(busy.current))
      }
    }

    const put = (item: Pick<CartItem, 'dish_id' | 'quantity'>, accept_warning?: string) =>
      request<Cart[]>('PUT', `/carts/items/${item.dish_id}`, {
        body: { quantity: item.quantity, accept_warning },
      })

    async function add(dish: DishToAdd) {
      const accepted = dish.unsafe_reason ?? undefined
      if (accepted !== undefined && !(await askUnsafe(dish.name, accepted))) return null
      const post = (accept_warning?: string) =>
        request<Cart[]>('POST', '/carts/items', {
          body: { dish_id: dish.id, quantity: 1, accept_warning },
        })
      return sendWithWarning(post, dish.name, false, accepted)
    }

    return {
      add: (dish) => change(dish.id, () => add(dish)),
      setQuantity: (item, quantity) =>
        change(item.dish_id, () =>
          sendWithWarning(
            (accept) => put({ dish_id: item.dish_id, quantity }, accept),
            item.name,
            true,
          ),
        ),
      remove: (item) =>
        change(item.dish_id, () => request<Cart[]>('DELETE', `/carts/items/${item.dish_id}`)),
      confirmAgain: (item, warning) =>
        change(item.dish_id, async () => {
          if (!(await askUnsafe(item.name, warning, true))) return null
          return sendWithWarning((accept) => put(item, accept), item.name, true, warning)
        }),
      clear: async (restaurant) => {
        if (!(await ask({ kind: 'clear', restaurant: restaurant.name }))) return
        try {
          await setCarts(await request<Cart[]>('DELETE', `/carts/${restaurant.id}`))
        } catch (error) {
          toast.error(messageOf(error))
        }
      },
      ask,
    }
  }, [ask])

  const value = useMemo(() => ({ ...actions, busyDishes }), [actions, busyDishes])
  return (
    <CartActionsContext value={value}>
      {children}
      <ConfirmDialog question={question} onAnswer={reply} />
    </CartActionsContext>
  )
}
