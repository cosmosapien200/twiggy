import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { cartOf, menu, openApp } from './app'

test('a closed restaurant can fill the cart but not check out', async () => {
  const cart = cartOf('R007', 'Lotus House', { dish_id: 'D0002', name: 'Mystery Dal', unsafe_reason: null })
  cart.restaurant.is_open = false
  const { sent } = openApp('/restaurants/R007', {
    'GET /restaurants/R007/menu': () => ({
      body: { ...menu, restaurant: { ...menu.restaurant, is_open: false, open_hours: '18:00-02:00', delivery_fee: 0 } },
    }),
    'POST /carts/items': () => ({ body: [cart] }),
  })
  expect(await screen.findByText(/not order until it opens/)).toBeVisible()
  expect(screen.getByText('Hours 18:00–02:00')).toBeVisible()
  expect(screen.getByText('Free delivery')).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Add Mystery Dal' }))
  expect(await screen.findByRole('button', { name: 'Go to checkout' })).toBeDisabled()
  expect(sent('POST /carts/items')).toHaveLength(1)
  expect(screen.getAllByRole('button', { name: 'One more Mystery Dal' })[0]).toBeEnabled()
})
