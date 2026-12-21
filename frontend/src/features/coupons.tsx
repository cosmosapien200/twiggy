import { useState } from 'react'
import { COUPONS, forgetCoupon, saveCoupon, savedCoupon } from '@/lib/offers'
import type { DishType, Order } from '@/api/types'
import { Button } from '@/components/ui/button'

/** Leaves out coupons that can't work: no biryani nearby, or already used. */
export function Coupons({ dishTypes, orders }: { dishTypes?: DishType[]; orders?: Order[] }) {
  const [saved, setSaved] = useState(savedCoupon)
  const usable = COUPONS.filter((coupon) => {
    if (coupon.code === 'BIRYANI20') return dishTypes?.some(({ name }) => name === 'Biryani')
    if (coupon.code !== 'TWIGGY50') return true
    return !orders?.some(({ status, bill }) => status !== 'CANCELLED' && bill.offer?.startsWith(coupon.offer))
  })
  return (
    <section aria-labelledby="coupons">
      <h2 id="coupons" className="text-2xl font-wide sm:text-3xl">Coupons</h2>
      <ul className="-mx-4 mt-3 scroll-row gap-3 px-4 py-1 sm:mx-0 sm:flex-wrap sm:overflow-visible sm:px-0">
        {usable.map(({ code, title, terms }) => (
          <li key={code} className="flex w-76 shrink-0 items-center gap-3 sm:w-84 rounded-xl bg-turmeric-soft p-4">
            <div className="min-w-0 flex-1">
              <h3 className="text-xl font-wide">{title}</h3>
              <p className="text-sm">{terms}</p>
              <p className="mt-2 w-fit rounded-md border-2 border-dashed border-ember bg-card px-2 text-sm font-bold text-ember">{code}</p>
            </div>
            <Button
              variant="outline" size="lg" className="border-input bg-card" aria-pressed={saved === code}
              aria-label={`Use ${code} at checkout`}
              onClick={() => {
                if (saved === code) forgetCoupon()
                else saveCoupon(code)
                setSaved(savedCoupon())
              }}
            >
              {saved === code ? 'Saved' : 'Use this'}
            </Button>
          </li>
        ))}
      </ul>
      <p role="status" className="text-sm text-muted-foreground not-empty:mt-2">{saved && `${saved} will be filled in at checkout.`}</p>
    </section>
  )
}
