import type { Bill, OrderLine } from '@/api/types'
import { rupees } from '@/lib/format'
import { UnsafeTag } from './food'

export function OrderLines({ lines }: { lines: OrderLine[] }) {
  return (
    <ul className="divide-y">
      {lines.map((line) => (
        <li key={line.dish_id} className="py-3">
          <div className="flex justify-between gap-4">
            <p>
              <span className="font-semibold">{line.name}</span>
              <span className="block text-sm text-muted-foreground tabular-nums">
                {line.quantity} × {rupees(line.unit_price)}
              </span>
            </p>
            <p className="font-semibold tabular-nums">{rupees(line.line_total)}</p>
          </div>
          {line.warning !== null && <UnsafeTag reason={line.warning} className="mt-1.5" />}
        </li>
      ))}
    </ul>
  )
}

export function BillSummary({ bill, totalLabel = 'To pay' }: { bill: Bill; totalLabel?: string }) {
  return (
    <dl className="space-y-2 tabular-nums">
      <Row label="Items" value={rupees(bill.item_total)} />
      <Row label="Delivery fee" value={bill.delivery_fee === 0 ? 'Free' : rupees(bill.delivery_fee)} />
      {(bill.discount > 0 || bill.offer !== null) && (
        <Row
          label="Discount"
          note={bill.offer}
          value={bill.discount > 0 ? `−${rupees(bill.discount)}` : rupees(0)}
          className="text-leaf"
        />
      )}
      <div className="flex items-baseline justify-between gap-4 border-t border-foreground/30 pt-3">
        <dt className="text-lg font-bold">{totalLabel}</dt>
        <dd className="text-2xl font-wide">{rupees(bill.total)}</dd>
      </div>
    </dl>
  )
}

function Row({
  label, value, note, className,
}: { label: string; value: string; note?: string | null; className?: string }) {
  return (
    <div className={`flex justify-between gap-4 ${className ?? ''}`}>
      <dt>
        {label}
        {note && <span className="block text-sm">{note}</span>}
      </dt>
      <dd className="whitespace-nowrap">{value}</dd>
    </div>
  )
}
