import { cn } from 'cn'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { isFinished, ordersQuery } from '@/api/queries'
import type { Order } from '@/api/types'
import { UnsafeTag } from '@/components/food'
import { EmptyState, ErrorState, Loading, PageTitle } from '@/components/states'
import { Button } from '@/components/ui/button'
import { OrderAgainButton } from '@/features/order-again'
import { formatTime, rupees } from '@/lib/format'
import { STATUS } from '@/lib/order-status'
import { Narrow } from './menu'

export function OrdersPage() {
  const { data: orders, error, isPending, refetch } = useQuery(ordersQuery)
  return (
    <Narrow>
      <title>Your orders · Twiggy</title>
      <PageTitle>Your orders</PageTitle>
      <div className="mt-5">
        {isPending ? (
          <Loading label="Loading your orders" />
        ) : !orders ? (
          <ErrorState error={error} onRetry={() => void refetch()} />
        ) : orders.length === 0 ? (
          <EmptyState title="No orders yet" action={<Button size="lg" asChild><Link to="/">Find food</Link></Button>}>
            Once you order, you can follow it here.
          </EmptyState>
        ) : (
          <ul className="space-y-4">
            {orders.map((order) => <OrderSummary key={order.id} order={order} />)}
          </ul>
        )}
      </div>
    </Narrow>
  )
}

function OrderSummary({ order }: { order: Order }) {
  return (
    <li className="relative rounded-xl border bg-card p-5">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-lg leading-snug font-bold">
            <Link to={`/orders/${order.id}`} className="underline-offset-4 after:absolute after:inset-0 hover:underline">{order.restaurant}</Link>
          </h2>
          <p className="text-sm text-muted-foreground">{formatTime(order.placed_at)}</p>
        </div>
        <div className="text-right">
          <p className="text-lg font-bold tabular-nums">{rupees(order.bill.total)}</p>
          <p className={cn('text-sm font-semibold', !isFinished(order) && 'rounded-sm bg-turmeric px-1.5')}>{STATUS[order.status].short}</p>
        </div>
      </div>
      <ul className="mt-2 space-y-1.5">
        {order.items.map((item) => (
          <li key={item.dish_id}>
            {item.quantity} × {item.name}
            {item.warning !== null && <UnsafeTag reason={item.warning} className="mt-0.5" />}
          </li>
        ))}
      </ul>
      {isFinished(order) && <OrderAgainButton order={order} className="relative z-10 mt-4" />}
    </li>
  )
}
