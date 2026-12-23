import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { openApp, orderOf, previewOf } from './app'

const preview = 'POST /orders/preview'
const place = 'POST /orders'
const placeButton = () => screen.findByRole('button', { name: /^Place order/ })

test('unsafe dishes are listed beside the button', async () => {
  openApp('/checkout/R007', { [preview]: () => ({ body: previewOf('a', 119) }) })
  await placeButton()
  const bill = screen.getByRole('region', { name: 'Bill' })
  expect(within(bill).getByText('Peanut Salad')).toBeVisible()
  expect(within(bill).getByText('It contains peanut')).toBeVisible()
})

test('double-clicking places one order', async () => {
  const { sent, router } = openApp('/checkout/R007', {
    [preview]: () => ({ body: previewOf('a', 119) }),
    [place]: () => ({ status: 201, body: orderOf('o1') }),
    'GET /orders/o1': () => ({ body: orderOf('o1') }),
  })
  await userEvent.dblClick(await placeButton())
  await waitFor(() => expect(router.state.location.pathname).toBe('/orders/o1'))
  expect(sent(place)).toEqual([{ confirmation_id: 'a' }])
})

test('after a conflict the new bill waits for the user', async () => {
  let previews = 0
  const { sent } = openApp('/checkout/R007', {
    [preview]: () => ({ body: ++previews === 1 ? previewOf('a', 119) : previewOf('b', 219) }),
    [place]: () => ({ status: 409, body: { detail: 'Your cart has changed' } }),
  })
  await userEvent.click(await placeButton())
  expect(await screen.findByText(/Your cart has changed/)).toBeVisible()
  expect(await screen.findByRole('button', { name: 'Place order · ₹219' })).toBeEnabled()
  expect(sent(place)).toEqual([{ confirmation_id: 'a' }])
})

test('an expired bill cannot be placed', async () => {
  openApp('/checkout/R007', { [preview]: () => ({ body: previewOf('a', 119, 0) }) })
  expect(await screen.findByRole('button', { name: 'Get a new bill' })).toBeVisible()
  expect(screen.queryByRole('button', { name: /^Place order/ })).toBeNull()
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

test('a lost reply is checked against the order list, never sent again', async () => {
  let placed = false
  const { sent, router } = openApp('/checkout/R007', {
    [preview]: () => ({ body: previewOf('a', 119) }),
    [place]: () => { placed = true; return 'offline' },
    'GET /orders': () => ({ body: placed ? [orderOf('o1')] : [] }),
    'GET /orders/o1': () => ({ body: orderOf('o1') }),
  })
  await userEvent.click(await placeButton())
  await waitFor(() => expect(router.state.location.pathname).toBe('/orders/o1'))
  expect(sent(place)).toHaveLength(1)
})
