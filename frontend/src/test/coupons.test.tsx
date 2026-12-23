import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, vi } from 'vitest'
import { openApp, previewOf } from './app'

// Coupons are switched off in the app. These keep their code tested until they come back.
const flag = vi.hoisted(() => ({ on: true }))
vi.mock('@/lib/offers', async (original) => ({
  ...(await original<typeof import('@/lib/offers')>()),
  get COUPONS_ENABLED() { return flag.on },
}))
afterEach(() => { flag.on = true })

const preview = 'POST /orders/preview'
const placeButton = () => screen.findByRole('button', { name: /^Place order/ })

test('while off, neither home nor checkout mentions coupons', async () => {
  const { COUPONS_ENABLED } = await vi.importActual<typeof import('@/lib/offers')>('@/lib/offers')
  flag.on = COUPONS_ENABLED
  const { router } = openApp('/', { [preview]: () => ({ body: previewOf('a', 119) }) })
  await screen.findByRole('heading', { name: 'Restaurants near you' })
  expect(screen.queryByText(/coupon|TWIGGY50/i)).toBeNull()
  await router.navigate('/checkout/R007')
  await placeButton()
  expect(screen.queryByText(/coupon/i)).toBeNull()
})

test('a coupon is sent for the restaurant in the address', async () => {
  const { sent } = openApp('/checkout/R007', { [preview]: () => ({ body: previewOf('a', 119) }) })
  await userEvent.type(await screen.findByRole('textbox', { name: 'Coupon code' }), 'HALF{Enter}')
  await screen.findByText('HALF')
  expect(sent(preview)).toEqual([{ restaurant_id: 'R007' }, { restaurant_id: 'R007', coupon_code: 'HALF' }])
})

test('a refused coupon keeps the bill, and a worse one says so', async () => {
  openApp('/checkout/R007', {
    [preview]: (body) => {
      if (!body?.coupon_code) return { body: previewOf('a', 119) }
      if (body.coupon_code === 'WORSE') return { body: previewOf('b', 130) }
      return { status: 422, body: { detail: 'No such coupon' } }
    },
  })
  await placeButton()
  const input = screen.getByRole('textbox', { name: 'Coupon code' })
  await userEvent.type(input, 'NOPE{Enter}')
  expect(await screen.findByText('No such coupon')).toBeVisible()
  expect(screen.getByRole('button', { name: 'Place order · ₹119' })).toBeEnabled()
  await userEvent.clear(input)
  await userEvent.type(input, 'WORSE{Enter}')
  expect(await screen.findByText(/went up from ₹119 to ₹130/)).toBeVisible()
})
