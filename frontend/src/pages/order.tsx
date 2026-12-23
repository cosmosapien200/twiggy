import { cn } from 'cn'
import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { toast } from 'sonner'
import { ApiError, messageOf, request } from '@/api/client'
import { isFinished, orderQuery, queryClient } from '@/api/queries'
import type { Order } from '@/api/types'
import flying from '@/assets/flying.webp'
import picnic from '@/assets/picnic.webp'
import { BillSummary, OrderLines } from '@/components/bill'
import { ErrorState, Loading } from '@/components/states'
import { RunProgress } from '@/components/twig'
import { Button } from '@/components/ui/button'
import { useCartActions } from '@/features/cart-actions-context'
import { OrderAgainButton } from '@/features/order-again'
import { useOrder } from '@/features/watch-order'
import { formatTime } from '@/lib/format'
import { STAGES, STATUS } from '@/lib/order-status'
import { Narrow } from './menu'

export function OrderPage() {
  const { id = '' } = useParams()
  const query = orderQuery(id)
  const { data: order, error, isPending, refetch } = useOrder(id)
  const { ask } = useCartActions()
  const [cancelling, setCancelling] = useState(false)

  if (isPending) return <Narrow><title>Your order · Twiggy</title><Loading label="Loading your order" /></Narrow>
  if (!order) {
    // A mistyped id is refused as invalid rather than missing, but it means the same here.
    const notFound = error instanceof ApiError && error.status === 422
    return (
      <Narrow>
        <title>Your order · Twiggy</title>
        <ErrorState
          error={notFound ? new ApiError(404, { detail: 'Order not found' }) : error}
          onRetry={() => void refetch()}
          action={<Button variant="outline" asChild><Link to="/orders">Your orders</Link></Button>}
        />
      </Narrow>
    )
  }

  async function cancel() {
    if (cancelling || !(await ask({ kind: 'cancel-order' }))) return
    setCancelling(true)
    try {
      const cancelled = await request<Order>('POST', `/orders/${id}/cancel`)
      await queryClient.cancelQueries({ queryKey: query.queryKey })
      queryClient.setQueryData(query.queryKey, cancelled)
    } catch (problem) {
      toast.error(messageOf(problem))
      void refetch()
    } finally {
      setCancelling(false)
    }
  }

  const status = STATUS[order.status]
  return (
    <>
      <title>{`${status.short} · ${order.restaurant} · Twiggy`}</title>
      <div className="mx-auto max-w-[72rem] px-4 pt-5 sm:px-6">
        <div className="grid gap-x-8 gap-y-5 overflow-hidden rounded-xl bg-turmeric roomy:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
          <img src={order.status === 'DELIVERED' ? picnic : flying} alt="" width={1600} height={800} className={cn('h-44 w-full object-cover sm:h-64 roomy:h-full roomy:max-h-88', order.status === 'CANCELLED' && 'hidden')} />
          <div className="p-5 roomy:py-8 roomy:pr-8">
            <p className="font-semibold">{order.restaurant}</p>
            <div role="status">
              <h1 className="mt-1 text-4xl font-wide sm:text-5xl">{status.title}</h1>
              <p className="mt-2 text-lg">{status.text}</p>
            </div>
            {!isFinished(order) && (
              <p className="mt-3 max-w-prose text-[0.95rem]">
                Deliveries are sped up for this demo and take 3 minutes. The real estimate was {order.eta_minutes} minutes.
              </p>
            )}
            {error && <p role="alert" className="mt-3 font-semibold">We can't get updates right now. We'll keep trying.</p>}
            {order.can_cancel && (
              <Button size="lg" variant="outline" className="mt-4 border-foreground bg-transparent hover:bg-foreground/10" disabled={cancelling} onClick={() => void cancel()}>
                {cancelling ? 'Cancelling…' : 'Cancel order'}
              </Button>
            )}
          </div>
        </div>
        {order.status !== 'CANCELLED' && (
          <div className="mt-6"><RunProgress stages={STAGES.map((stage) => STATUS[stage].short)} reached={STAGES.indexOf(order.status)} /></div>
        )}
      </div>
      <Narrow>
        <dl className="grid gap-4 sm:grid-cols-2">
          <div><dt className="text-muted-foreground">Delivering to</dt><dd className="font-semibold">{order.delivery_address}</dd></div>
          <div><dt className="text-muted-foreground">Placed</dt><dd className="font-semibold">{formatTime(order.placed_at)}</dd></div>
          {order.cancelled_at && <div><dt className="text-muted-foreground">Cancelled</dt><dd className="font-semibold">{formatTime(order.cancelled_at)}</dd></div>}
        </dl>
        <h2 className="mt-8 border-b-2 border-foreground/80 pb-2 text-xl font-bold">What you ordered</h2>
        <OrderLines lines={order.items} />
        <div className="mt-4"><BillSummary bill={order.bill} totalLabel="Total" /></div>
        <div className="mt-8 flex flex-wrap gap-3">
          {isFinished(order) && <OrderAgainButton order={order} />}
          <Button size="lg" variant={isFinished(order) ? 'outline' : 'default'} asChild><Link to="/">Find more food</Link></Button>
          <Button size="lg" variant="outline" asChild><Link to="/orders">All orders</Link></Button>
        </div>
      </Narrow>
    </>
  )
}
