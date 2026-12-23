import type { Cart } from '@/api/types'

/** Off for now, like the backend's own switch in pricing/service.py. See decision 26. */
export const COUPONS_ENABLED: boolean = false

// No endpoint lists the coupons, so they are copied from HANDOFF.md. Checkout decides what applies.
// `offer` is how a bill names a coupon that works once, to tell whether it has been used.
export const COUPONS = [
  { code: 'TWIGGY50', title: '50% off, up to ₹100', terms: 'Orders of ₹149 or more. Works once.', offer: '50% off up to ₹100' },
  { code: 'BIRYANI20', title: '20% off biryanis', terms: 'Any biryani, any restaurant.' },
  { code: 'FLAT75', title: '₹75 off', terms: 'Orders of ₹499 or more, at selected restaurants.' },
] as const
export type CouponCode = (typeof COUPONS)[number]['code']

/** Worth trying on this cart. Whether it really works is up to checkout. */
export function couponsToTry(cart: Cart | undefined) {
  if (!cart) return []
  const total = cart.item_total
  return COUPONS.filter(({ code }) => {
    if (code === 'TWIGGY50') return total >= 149
    if (code === 'BIRYANI20') return cart.items.some((item) => /biryani/i.test(item.name))
    return total >= 499
  })
}

const KEY = 'twiggy.coupon'
/** Fills in the code at checkout. The user still presses Apply. */
export const saveCoupon = (code: string) => sessionStorage.setItem(KEY, code)
export const savedCoupon = () => sessionStorage.getItem(KEY) ?? ''
export const forgetCoupon = () => sessionStorage.removeItem(KEY)
