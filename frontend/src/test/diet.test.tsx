import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { menu, openApp } from './app'

const [salad] = menu.dishes
const mixed = {
  ...menu,
  dishes: [
    { ...salad, id: 'D1', name: 'Jain Thali', is_jain: true, unsafe_reason: null },
    { ...salad, id: 'D2', name: 'Onion Dosa', unsafe_reason: null },
    { ...salad, id: 'D3', name: 'Egg Roll', food_type: 'egg', unsafe_reason: null },
    { ...salad, id: 'D4', name: 'Fish Fry', food_type: 'nonveg', unsafe_reason: null },
  ],
}
const profileOf = (diet: string) => ({
  body: { diet, allergens: [], city: 'Bengaluru', address: null, latitude: null, longitude: null, default_budget: null },
})
const shown = () => screen.queryAllByRole('heading', { level: 3 }).map((title) => title.textContent)

test.each([
  ['nonveg', 'All', 4],
  ['eggetarian', 'Eggetarian', 3],
  ['veg', 'Veg', 2],
  ['jain', 'Jain', 1],
])('a menu starts from a %s profile', async (diet, label, count) => {
  const { sent } = openApp('/restaurants/R007', {
    'GET /restaurants/R007/menu': () => ({ body: mixed }), 'GET /profile': () => profileOf(diet),
  })
  await waitFor(() => expect(screen.getByRole('radio', { name: label })).toBeChecked())
  expect(shown()).toHaveLength(count)
  await userEvent.click(screen.getByRole('radio', { name: 'Jain' }))
  expect(shown()).toEqual(['Jain Thali'])
  await userEvent.click(screen.getByRole('radio', { name: 'All' }))
  expect(shown()).toHaveLength(4)
  expect(sent('PUT /profile')).toEqual([]) // looking around never changes the profile
})

test('the restaurant list starts from the profile, and passes a choice on to the menu', async () => {
  const { queries, router } = openApp('/', { 'GET /profile': () => profileOf('veg') })
  const picker = await screen.findByRole('group', { name: 'Show dishes for this diet' })
  expect(within(picker).getByRole('radio', { name: 'Veg' })).toBeChecked()
  expect(queries.filter((url) => url.includes('diet='))).toEqual([]) // the API already uses the profile

  await userEvent.click(within(picker).getByRole('radio', { name: 'Eggetarian' }))
  await waitFor(() => expect(queries.some((url) => url.includes('diet=eggetarian'))).toBe(true))
  await userEvent.click(await screen.findByRole('link', { name: 'Lotus House' }))
  expect(router.state.location.search).toBe('?diet=eggetarian')
  await waitFor(() => expect(screen.getByRole('radio', { name: 'Eggetarian' })).toBeChecked())
})
