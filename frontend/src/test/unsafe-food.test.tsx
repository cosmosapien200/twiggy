import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { cartOf, emptyCart, openApp } from './app'

const add = 'POST /cart/items'
const press = async (name: string | RegExp) => userEvent.click(await screen.findByRole('button', { name }))
const popup = () => screen.findByRole('alertdialog')

test('a menu tags unsafe dishes with the reason, and never calls unknown allergens safe', async () => {
  openApp('/restaurants/R007', {})
  const salad = (await screen.findByRole('heading', { name: 'Peanut Salad' })).closest('li')!
  expect(within(salad).getByText('Unsafe')).toBeVisible()
  expect(within(salad).getByText('It contains peanut')).toBeVisible()
  const dal = screen.getByRole('heading', { name: 'Mystery Dal' }).closest('li')!
  expect(within(dal).getByText('Allergens not confirmed')).toBeVisible()
  expect(within(dal).queryByText('No allergens listed')).toBeNull()
})

test('descriptions are shown as plain text', async () => {
  openApp('/restaurants/R007', {})
  expect((await screen.findAllByText(/<img src=x/)).length).toBeGreaterThan(0)
  expect(document.querySelector('img[src="x"], img[onerror]')).toBeNull()
})

test('cancelling the popup sends nothing, and Cancel has the focus', async () => {
  const { sent } = openApp('/restaurants/R007', {})
  await press('Add Peanut Salad')
  await popup()
  expect(sent(add)).toEqual([])
  await waitFor(() => expect(screen.getByRole('button', { name: 'Cancel' })).toHaveFocus())
  await userEvent.keyboard('{Enter}')
  await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull())
  expect(sent(add)).toEqual([])
})

test('accepting sends exactly the warning that was shown', async () => {
  const { sent } = openApp('/restaurants/R007', { [add]: () => ({ body: cartOf('R007', 'Lotus House') }) })
  await press('Add Peanut Salad')
  await press('Add anyway')
  await screen.findAllByRole('button', { name: 'One more Peanut Salad' })
  expect(sent(add)).toEqual([{ dish_id: 'D0001', quantity: 1, accept_warning: 'It contains peanut' }])
})

test('a warning that changed is shown again instead of being accepted automatically', async () => {
  const { sent } = openApp('/restaurants/R007', {
    [add]: () => ({ status: 422, body: { detail: 'Not safe', dish_id: 'D0001', warning: 'It contains peanut, soy' } }),
  })
  await press('Add Peanut Salad')
  await press('Add anyway')
  expect(await screen.findByText('It contains peanut, soy.')).toBeVisible()
  expect(sent(add)).toHaveLength(1)
  await press('Cancel')
  await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull())
  expect(sent(add)).toHaveLength(1)
})

test('switching restaurants asks everything before clearing the old cart', async () => {
  const { sent } = openApp('/restaurants/R007', {
    'GET /cart': () => ({ body: cartOf('R003', 'Copper Table', { dish_id: 'D0009', name: 'Dosa', unsafe_reason: null }) }),
    'DELETE /cart': () => ({ body: emptyCart }),
    [add]: () => ({ body: cartOf('R007', 'Lotus House') }),
  })
  await screen.findAllByText('Dosa')
  await press('Add Peanut Salad')
  await press('Start new cart')
  await press('Cancel')
  await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull())
  expect(sent('DELETE /cart')).toHaveLength(0)

  await press('Add Peanut Salad')
  await press('Start new cart')
  await press('Add anyway')
  await waitFor(() => expect(sent(add)).toHaveLength(1))
  expect(sent('DELETE /cart')).toHaveLength(1)
})

test('a cart with an unconfirmed warning cannot go to checkout until it is confirmed', async () => {
  const { sent } = openApp('/cart', {
    'GET /cart': () => ({ body: cartOf('R007', 'Lotus House', { quantity: 3, needs_confirmation: true }) }),
    'PUT /cart/items/D0001': () => ({ body: cartOf('R007', 'Lotus House', { quantity: 3 }) }),
  })
  expect(await screen.findByRole('button', { name: 'Go to checkout' })).toBeDisabled()
  await press('Review warning for Peanut Salad')
  await press('Keep anyway')
  expect(await screen.findByRole('link', { name: 'Go to checkout' })).toBeVisible()
  expect(sent('PUT /cart/items/D0001')).toEqual([{ quantity: 3, accept_warning: 'It contains peanut' }])
})
