import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { cartOf, openApp, orderOf, previewOf } from './app'

const safe = { unsafe_reason: null }
const dosa = cartOf('R003', 'Copper Table', { dish_id: 'D0009', name: 'Dosa', ...safe })
const dal = cartOf('R007', 'Lotus House', { dish_id: 'D0002', name: 'Mystery Dal', quantity: 2, ...safe })
const both = { 'GET /carts': () => ({ body: [dosa, dal] }) }
const openCart = (name: string) => screen.findByRole('region', { name })

test('adding from another restaurant starts a second cart without asking', async () => {
  const { sent } = openApp('/restaurants/R007', {
    'GET /carts': () => ({ body: [dosa] }),
    'POST /carts/items': () => ({ body: [dal, dosa] }),
  })
  const cart = await screen.findByRole('complementary', { name: 'Your cart' })
  expect(await within(cart).findByText(/Nothing from Lotus House yet/)).toBeInTheDocument()
  await userEvent.click(await screen.findByRole('button', { name: 'Add Mystery Dal' }))
  expect(await within(cart).findByText('Mystery Dal')).toBeInTheDocument()
  expect(within(cart).queryByText('Dosa')).toBeNull()
  expect(within(cart).getByRole('link', { name: 'See 1 cart from other restaurants' })).toBeInTheDocument()
  expect(screen.queryByRole('alertdialog')).toBeNull()
  expect(sent('POST /carts/items')).toEqual([{ dish_id: 'D0002', quantity: 1 }])
})

test('the cart page lists every restaurant and opens one at a time', async () => {
  const { router } = openApp('/cart', both)
  expect(within(await openCart('Copper Table')).getByText('Dosa')).toBeVisible()
  const list = screen.getByRole('navigation', { name: 'Your carts' })
  expect(within(list).getByRole('link', { name: /Copper Table/ })).toHaveAttribute('aria-current', 'true')
  await userEvent.click(within(list).getByRole('link', { name: /Lotus House/ }))
  const opened = await openCart('Lotus House')
  expect(within(opened).getByText('Mystery Dal')).toBeVisible()
  expect(within(opened).queryByText('Dosa')).toBeNull()
  expect(within(opened).getByRole('link', { name: 'Go to checkout' })).toHaveAttribute('href', '/checkout/R007')
  expect(router.state.location.pathname).toBe('/cart/R007')
})

test('the header counts every cart', async () => {
  openApp('/cart', both)
  expect(await screen.findByRole('link', { name: /3 items · ₹200/ })).toBeInTheDocument()
})

test('clearing one cart asks first and leaves the other', async () => {
  const { sent } = openApp('/cart/R007', { ...both, 'DELETE /carts/R007': () => ({ body: [dosa] }) })
  const clear = async () => userEvent.click(within(await openCart('Lotus House')).getByRole('button', { name: 'Clear this cart' }))
  await clear()
  await userEvent.click(await screen.findByRole('button', { name: 'Keep my cart' }))
  expect(sent('DELETE /carts/R007')).toHaveLength(0)
  await clear()
  await userEvent.click(await screen.findByRole('button', { name: 'Clear cart' }))
  expect(within(await openCart('Copper Table')).getByText('Dosa')).toBeVisible()
  expect(sent('DELETE /carts/R007')).toHaveLength(1)
})

test('changing a cart keeps the restaurants in place', async () => {
  // The API returns the cart that changed first.
  openApp('/cart/R007', { ...both, 'PUT /carts/items/D0002': () => ({ body: [{ ...dal, item_total: 300 }, dosa] }) })
  await userEvent.click(within(await openCart('Lotus House')).getByRole('button', { name: 'One more Mystery Dal' }))
  const list = screen.getByRole('navigation', { name: 'Your carts' })
  await within(list).findByText(/₹300/)
  expect(within(list).getAllByRole('link').map((link) => link.getAttribute('href'))).toEqual(['/cart/R003', '/cart/R007'])
})

test('checkout previews the restaurant in the address, with or without a coupon', async () => {
  const { sent, router } = openApp('/checkout/R007', {
    ...both,
    'POST /orders/preview': () => ({ body: previewOf('a', 119) }),
    'POST /orders': () => ({ status: 201, body: orderOf('o1') }),
    'GET /orders/o1': () => ({ body: orderOf('o1') }),
  })
  await userEvent.type(await screen.findByRole('textbox', { name: 'Coupon code' }), 'HALF{Enter}')
  await screen.findByText('HALF')
  await userEvent.click(await screen.findByRole('button', { name: /^Place order/ }))
  await waitFor(() => expect(router.state.location.pathname).toBe('/orders/o1'))
  expect(sent('POST /orders/preview')).toEqual([{ restaurant_id: 'R007' }, { restaurant_id: 'R007', coupon_code: 'HALF' }])
})
