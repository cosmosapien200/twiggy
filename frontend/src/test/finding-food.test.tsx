import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { toast } from 'sonner'
import { cartOf, emptyCart, menu, openApp, orderOf } from './app'

const add = 'POST /cart/items'

test('a dish picture leads to the nearest restaurants that sell it', async () => {
  const { queries, router } = openApp('/', {})
  await userEvent.click(await screen.findByRole('link', { name: /^Salad/ }))
  expect(await screen.findByRole('heading', { name: 'Salad near you' })).toBeVisible()
  expect(router.state.location.pathname).toBe('/search')
  const query = new URLSearchParams(queries.findLast((url) => url.includes('/restaurants?'))!.split('?')[1])
  expect(query.get('dish')).toBe('Salad')
  expect(query.get('sort_by')).toBe('distance')
  expect(screen.getByRole('link', { name: /^Salad/ })).toHaveAttribute('aria-current', 'true')

  // The best match is named, with its warning, before anyone opens the menu.
  const card = (await screen.findByRole('heading', { name: 'Lotus House' })).closest('li')!
  expect(within(card).getByText('Peanut Salad')).toBeVisible()
  expect(within(card).getByText('It contains peanut')).toBeVisible()
})

test('only kinds of dish that can be ordered here are offered', async () => {
  openApp('/', {})
  await screen.findByRole('link', { name: /^Salad/ })
  expect(screen.queryByRole('link', { name: /^Biryani/ })).toBeNull()
  expect(screen.queryByText('BIRYANI20')).toBeNull()
})

test('searching opens the results', async () => {
  const { router } = openApp('/', {})
  await userEvent.type(await screen.findByRole('searchbox'), 'salad{Enter}')
  expect(await screen.findByRole('heading', { name: 'Results for “salad”' })).toBeVisible()
  expect(router.state.location.search).toBe('?query=salad')
})

test('a menu lists the versions of a dish together', async () => {
  const [salad] = menu.dishes
  const version = (id: string, name: string, price: number) => ({ ...salad, id, name, price, unsafe_reason: null })
  openApp('/restaurants/R007', {
    'GET /restaurants/R007/menu': () => ({
      body: { ...menu, dishes: [version('D1', 'Veg Thali (Large)', 300), version('D2', 'Kheer', 90), version('D3', 'Veg Thali', 200)] },
    }),
  })
  const thali = await screen.findByRole('region', { name: /^Veg Thali/ })
  expect(within(thali).getAllByRole('heading', { level: 3 }).map((heading) => heading.textContent)).toEqual(['Veg Thali', 'Veg Thali (Large)'])
  expect(within(screen.getByRole('region', { name: 'More dishes' })).getByRole('heading', { name: 'Kheer' })).toBeVisible()
})

test('ordering again still asks about an unsafe dish, and cancelling adds nothing', async () => {
  const { sent, router } = openApp('/', { 'GET /orders': () => ({ body: [orderOf('o1')] }) })
  await userEvent.click(await screen.findByRole('button', { name: 'Order again from Lotus House' }))
  await screen.findByRole('alertdialog')
  expect(sent(add)).toEqual([])
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  await waitFor(() => expect(screen.getByRole('button', { name: 'Order again from Lotus House' })).toBeEnabled())
  expect(sent(add)).toEqual([])
  expect(router.state.location.pathname).toBe('/')
})

test('ordering again keeps the current cart unless told otherwise', async () => {
  const { sent } = openApp('/', {
    'GET /orders': () => ({ body: [orderOf('o1')] }),
    'GET /cart': () => ({ body: cartOf('R003', 'Copper Table', { dish_id: 'D0009' }) }),
    'DELETE /cart': () => ({ body: emptyCart }),
  })
  await userEvent.click(await screen.findByRole('button', { name: 'Order again from Lotus House' }))
  await screen.findByRole('alertdialog')
  await userEvent.click(screen.getByRole('button', { name: /^(Keep|Cancel)/ }))
  await waitFor(() => expect(screen.getByRole('button', { name: 'Order again from Lotus House' })).toBeEnabled())
  expect(sent('DELETE /cart')).toEqual([])
  expect(sent(add)).toEqual([])
})

test('ordering again from a restaurant that is now too far away changes nothing', async () => {
  vi.spyOn(toast, 'error')
  const { sent } = openApp('/', {
    'GET /orders': () => ({ body: [orderOf('o1')] }),
    'GET /cart': () => ({ body: cartOf('R003', 'Copper Table', { dish_id: 'D0009' }) }),
    'GET /restaurants/R007/menu': () => ({ body: { ...menu, restaurant: { ...menu.restaurant, delivery_fee: null } } }),
  })
  await userEvent.click(await screen.findByRole('button', { name: 'Order again from Lotus House' }))
  await waitFor(() => expect(toast.error).toHaveBeenCalledWith(expect.stringContaining('too far away')))
  expect(screen.queryByRole('alertdialog')).toBeNull()
  expect(sent('DELETE /cart')).toEqual([])
})

test("a menu's banner leaves out dishes that don't suit the person", async () => {
  const [salad] = menu.dishes
  openApp('/restaurants/R007', {
    'GET /restaurants/R007/menu': () => ({
      body: { ...menu, dishes: [
        { ...salad, id: 'D1', name: 'Butter Chicken', unsafe_reason: "It isn't vegetarian" },
        { ...salad, id: 'D2', name: 'Gulab Jamun', unsafe_reason: null },
      ] },
    }),
  })
  const banner = (await screen.findByRole('heading', { name: 'Lotus House' })).closest('header')!
  const pictures = [...banner.querySelectorAll('img')].map((image) => image.getAttribute('src'))
  expect(pictures).toEqual([expect.stringContaining('gulab-jamun')])
})

test('every dish photo is credited', async () => {
  const photos = Object.keys(import.meta.glob('@/assets/dishes/*.webp')).map((path) => path.split('/').at(-1)!.replace('.webp', ''))
  const { default: credits } = await import('@/assets/dishes/credits.json')
  expect(credits.map(({ dish }) => dish.toLowerCase().replaceAll(' ', '-')).sort()).toEqual(photos.sort())
  expect(credits.every(({ author, page, licence }) => author && page && licence)).toBe(true)
})

test('a menu lists dishes that suit the person before better rated ones that do not', async () => {
  const [salad] = menu.dishes
  const version = (id: string, name: string, rating: number, unsafe_reason: string | null) => ({ ...salad, id, name, rating, unsafe_reason })
  openApp('/restaurants/R007', {
    'GET /restaurants/R007/menu': () => ({
      body: { ...menu, dishes: [
        version('D1', 'Egg Biryani', 4.9, "It doesn't fit a veg diet"), version('D2', 'Egg Biryani (Large)', 4.8, "It doesn't fit a veg diet"),
        version('D3', 'Paneer Biryani', 3.5, null), version('D4', 'Paneer Biryani (Large)', 3.4, null),
      ] },
    }),
  })
  const headings = await screen.findAllByRole('heading', { name: /Biryani\d options$/ })
  expect(headings.map((heading) => heading.textContent)).toEqual(['Paneer Biryani2 options', 'Egg Biryani2 options'])
})
