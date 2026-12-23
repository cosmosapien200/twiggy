import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { ApiError, messageOf, request, serverNow } from '@/api/client'
import { cartAt, cartsQuery, ordersQuery, queryClient, refreshCarts, useCarts, useProfile } from '@/api/queries'
import type { Order, Preview } from '@/api/types'
import { BillSummary, OrderLines } from '@/components/bill'
import { UnsafeTag } from '@/components/food'
import { ErrorState, Loading, Notice, PageTitle } from '@/components/states'
import { Button } from '@/components/ui/button'
import { useCartActions } from '@/features/cart-actions-context'
import { TextField } from '@/features/profile-fields'
import { COUPONS_ENABLED, couponsToTry, forgetCoupon, savedCoupon } from '@/lib/offers'
import { rupees } from '@/lib/format'

type Phase =
  | 'idle'
  | 'previewing'
  | 'placing'
  | 'uncertain' // placing got no clear answer, and we couldn't check either

/**
 * Preview, then place. A bill is only ever placed by pressing the button under it: when anything
 * changes, a new preview replaces it and the user has to press again.
 */
function useCheckout(restaurantId: string) {
  const navigate = useNavigate()
  const { confirmAgain } = useCartActions()
  const [preview, setPreview] = useState<Preview | null>(null)
  const [coupon, setCoupon] = useState<string | null>(null) // the one in the current preview
  const [phase, setPhase] = useState<Phase>('idle')
  const [error, setError] = useState<unknown>(null) // no bill could be made
  const [notice, setNotice] = useState<string | null>(null)
  const [couponError, setCouponError] = useState<string | null>(null)
  const locked = useRef(false) // blocks a second click before React re-renders
  const knownOrders = useRef<Set<string> | null>(null)

  /** Ask for a bill. If a dish needs confirming, show its popup and ask again. */
  const fetchPreview = useCallback(
    async (code: string | null): Promise<Preview> => {
      for (;;) {
        try {
          return await request<Preview>('POST', '/orders/preview', {
            body: { restaurant_id: restaurantId, coupon_code: code ?? undefined },
          })
        } catch (problem) {
          if (!(problem instanceof ApiError) || !problem.unsafe) throw problem
          const { dishId, warning } = problem.unsafe
          const item = cartAt(await refreshCarts(), restaurantId)?.items.find(({ dish_id }) => dish_id === dishId)
          if (!item || !(await confirmAgain(item, warning))) throw problem
        }
      }
    },
    [confirmAgain, restaurantId],
  )

  const show = useCallback((next: Preview, code: string | null) => {
    setPreview(next)
    setCoupon(code)
    setError(null)
  }, [])

  /** Replace a bill that no longer works. A coupon that no longer applies is dropped. */
  const renew = useCallback(
    async (code: string | null): Promise<boolean> => {
      setPhase('previewing')
      setPreview(null)
      try {
        try {
          show(await fetchPreview(code), code)
        } catch (problem) {
          if (!code || !(problem instanceof ApiError) || problem.unsafe || problem.isUncertain) throw problem
          show(await fetchPreview(null), null)
          setCouponError(problem.message)
        }
      } catch (problem) {
        setError(problem)
        return false
      } finally {
        void queryClient.invalidateQueries({ queryKey: cartsQuery.queryKey })
        setPhase('idle')
      }
      return true
    },
    [fetchPreview, show],
  )

  const started = useRef(false)
  useEffect(() => {
    if (started.current) return
    started.current = true
    void renew(null)
    // Remembered so that, if placing gets cut off, a new order can be recognised.
    queryClient
      .fetchQuery(ordersQuery)
      .then((orders) => (knownOrders.current = new Set(orders.map(({ id }) => id))))
      .catch(() => {})
  }, [renew])

  async function applyCoupon(code: string | null) {
    if (locked.current) return
    locked.current = true
    setPhase('previewing')
    setCouponError(null)
    setNotice(null)
    try {
      const next = await fetchPreview(code)
      if (code && preview && next.bill.total > preview.bill.total) {
        setNotice(
          `This coupon replaces the automatic offer, so your bill went up from ${rupees(preview.bill.total)} to ${rupees(next.bill.total)}. Remove it to go back.`,
        )
      }
      show(next, code)
    } catch (problem) {
      setCouponError(messageOf(problem)) // the earlier bill stays, and still works
    } finally {
      setPhase('idle')
      locked.current = false
    }
  }

  const finish = (order: Order) => {
    forgetCoupon()
    queryClient.setQueryData(['order', order.id], order)
    void queryClient.invalidateQueries({ queryKey: cartsQuery.queryKey })
    void queryClient.invalidateQueries({ queryKey: ordersQuery.queryKey })
    void navigate(`/orders/${order.id}`, { replace: true })
  }

  /** After a lost connection, find out whether the order exists before allowing another try. */
  async function settle() {
    try {
      const orders = await request<Order[]>('GET', '/orders')
      const known = knownOrders.current
      const placed = known && orders.find(({ id }) => !known.has(id))
      if (placed) return finish(placed)
      const latest = orders.find((order) => order.restaurant_id === restaurantId)
      if (!known && latest) {
        // We can't tell a new order from an old one, but an emptied cart means it went through.
        if (!cartAt(await refreshCarts(), restaurantId)) return finish(latest)
      }
      setNotice("The connection dropped, but we checked and your order wasn't placed. You can try again.")
      setPhase('idle')
    } catch {
      setPhase('uncertain')
    }
  }

  async function checkAgain() {
    if (locked.current) return
    locked.current = true
    setPhase('placing')
    await settle()
    locked.current = false
  }

  async function place() {
    if (!preview || locked.current) return
    locked.current = true
    setPhase('placing')
    setNotice(null)
    try {
      finish(
        await request<Order>('POST', '/orders', {
          body: { confirmation_id: preview.confirmation_id },
        }),
      )
    } catch (problem) {
      if (problem instanceof ApiError && !problem.isUncertain) {
        if (await renew(coupon)) {
          setNotice(`${problem.message}. This is your new bill, so check it before you place the order.`)
        }
      } else {
        await settle()
      }
    } finally {
      locked.current = false
    }
  }

  return { restaurantId, preview, coupon, phase, error, notice, couponError, renew: () => renew(coupon), applyCoupon, place, checkAgain }
}

/** Each restaurant's cart is its own order, so the page starts afresh for another one. */
export function CheckoutPage() {
  const { restaurantId = '' } = useParams()
  return <Checkout key={restaurantId} restaurantId={restaurantId} />
}

function Checkout({ restaurantId }: { restaurantId: string }) {
  const checkout = useCheckout(restaurantId)
  const { preview, phase, error, notice } = checkout
  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
      <title>Checkout · Twiggy</title>
      <PageTitle>Checkout</PageTitle>
      {preview ? (
        <Bill checkout={checkout} preview={preview} />
      ) : error ? (
        <div className="mt-6">
          <ErrorState
            title="This can't be ordered yet"
            error={error}
            onRetry={() => void checkout.renew()}
            action={<Button variant="outline" asChild><Link to={`/cart/${restaurantId}`}>Back to cart</Link></Button>}
          />
        </div>
      ) : (
        <div className="mt-6">
          {notice && <Notice live className="mb-6">{notice}</Notice>}
          <Loading label={phase === 'placing' ? 'Placing your order' : 'Working out your bill'} />
        </div>
      )}
    </div>
  )
}

function useExpired(expiresAt: string) {
  const [expired, setExpired] = useState<string | null>(null)
  useEffect(() => {
    const timer = setTimeout(() => setExpired(expiresAt), Math.max(0, Date.parse(expiresAt) - serverNow()))
    return () => clearTimeout(timer)
  }, [expiresAt])
  return expired === expiresAt
}

function Bill({ checkout, preview }: { checkout: ReturnType<typeof useCheckout>; preview: Preview }) {
  const { phase, notice } = checkout
  const { data: profile } = useProfile()
  const expired = useExpired(preview.expires_at)
  const unsafe = preview.items.filter((item) => item.warning !== null)
  return (
    <div className="mt-6 grid gap-x-12 gap-y-8 roomy:grid-cols-[minmax(0,1fr)_22rem]">
      <div className="min-w-0 space-y-8">
        {notice && <Notice live>{notice}</Notice>}
        <section aria-labelledby="deliver-to">
          <h2 id="deliver-to" className="text-xl font-bold">Delivering to</h2>
          <p className="mt-1 text-lg">{preview.delivery_address}</p>
          <p className="text-muted-foreground">About {preview.eta_minutes} minutes</p>
          {profile && profile.address === null && (
            <Notice className="mt-3">
              We only have your city.{' '}
              <Link to={`/profile?next=/checkout/${checkout.restaurantId}#address`} className="font-bold underline underline-offset-4">Add your full address</Link>
            </Notice>
          )}
        </section>
        <section aria-labelledby="your-order">
          <h2 id="your-order" className="border-b-2 border-foreground/80 pb-2 text-xl font-bold">{preview.restaurant}</h2>
          <OrderLines lines={preview.items} />
        </section>
        {COUPONS_ENABLED && <CouponForm checkout={checkout} />}
      </div>

      <section aria-label="Bill" className="h-fit space-y-4 rounded-xl bg-turmeric-soft p-5 roomy:sticky roomy:top-22">
        <BillSummary bill={preview.bill} />
        {preview.over_budget_by > 0 && preview.budget !== null && (
          <p className="font-semibold">
            This is {rupees(preview.over_budget_by)} over your {rupees(preview.budget)} budget. You can still order.
          </p>
        )}
        {unsafe.length > 0 && (
          <div className="space-y-3 rounded-lg border-2 border-unsafe bg-background p-3.5">
            <p className="font-bold text-unsafe">
              {unsafe.length === 1 ? "This dish isn't safe for you" : `These ${unsafe.length} dishes aren't safe for you`}
            </p>
            <ul className="space-y-3">
              {unsafe.map((item) => (
                <li key={item.dish_id}>
                  <p className="font-semibold">{item.name}</p>
                  <UnsafeTag reason={item.warning!} className="mt-1" />
                </li>
              ))}
            </ul>
          </div>
        )}
        {phase === 'uncertain' ? (
          <div role="alert" className="space-y-3">
            <p className="font-semibold">
              The connection dropped while placing your order, so we don't know if it went through. Check before trying again.
            </p>
            <Button size="lg" className="h-12 w-full text-base font-bold" onClick={() => void checkout.checkAgain()}>Check my orders</Button>
          </div>
        ) : expired && phase === 'idle' ? (
          <div role="alert" className="space-y-3">
            <p className="font-semibold">This bill has expired. Get a new one to place your order.</p>
            <Button size="lg" className="h-12 w-full text-base font-bold" onClick={() => void checkout.renew()}>Get a new bill</Button>
          </div>
        ) : (
          <Button
            size="lg" className="h-12 w-full text-base font-bold"
            disabled={phase !== 'idle'} onClick={() => void checkout.place()}
          >
            {phase === 'placing' ? 'Placing order…' : phase === 'previewing' ? 'Updating bill…' : `Place order · ${rupees(preview.bill.total)}`}
          </Button>
        )}
        <p className="text-sm">This is a demo, so no money is taken and no food arrives.</p>
      </section>
    </div>
  )
}

function CouponForm({ checkout }: { checkout: ReturnType<typeof useCheckout> }) {
  const { coupon, couponError, phase } = checkout
  const [code, setCode] = useState(savedCoupon)
  const { data: carts } = useCarts()
  const ideas = couponsToTry(cartAt(carts, checkout.restaurantId)).filter((idea) => idea.code !== code)
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (code.trim()) void checkout.applyCoupon(code.trim())
  }
  if (coupon) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p>Coupon <strong>{coupon.toUpperCase()}</strong> applied</p>
        <Button variant="outline" disabled={phase !== 'idle'} onClick={() => void checkout.applyCoupon(null)}>Remove coupon</Button>
      </div>
    )
  }
  return (
    <section aria-labelledby="coupon" className="space-y-3">
    <h2 id="coupon" className="text-xl font-bold">Have a coupon?</h2>
    <form onSubmit={submit} className="flex max-w-md items-start gap-2">
      <TextField
        className="flex-1" label="Coupon code" autoComplete="off" autoCapitalize="characters" maxLength={50}
        value={code} error={couponError ?? undefined} onChange={(event) => setCode(event.target.value)}
      />
      <Button type="submit" variant="outline" className="mt-[1.875rem] h-11 border-input" disabled={phase !== 'idle' || !code.trim()}>Apply</Button>
    </form>
    {ideas.length > 0 && (
      <ul className="flex flex-wrap gap-2">
        {ideas.map((idea) => (
          <li key={idea.code}>
            <Button type="button" variant="outline" className="h-auto min-h-10 border-dashed border-ember text-base whitespace-normal" onClick={() => setCode(idea.code)}>
              <strong>{idea.code}</strong> {idea.title}
            </Button>
          </li>
        ))}
      </ul>
    )}
    </section>
  )
}
