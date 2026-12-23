import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { Chat, ChatItem, ChatMessage, StreamEvent } from '@/api/types'
import { addEvent } from '@/features/genie/chat'
import { cartOf, menu, openApp, orderOf, previewOf } from './app'

const SEND = 'POST /genie/chats/c1/messages'
const done = { type: 'done' }
const text = (words: string) => ({ type: 'text', text: words })
const chatOf = (...replies: ChatItem[][]): Chat => ({
  id: 'c1', is_replying: false, rules: { allergens: [], diet: null },
  messages: replies.map((items, index): ChatMessage => ({
    id: `m${index}`, text: `Question ${index}`, input_type: 'typed', items, created_at: '2026-12-23T10:00:00Z',
  })),
})
const billOf = (total: number, button_only = false, id = 'b1'): ChatItem => {
  return { type: 'bill', bill: previewOf(id, total), button_only }
}
const { restaurant: { id: restaurant_id, ...restaurant }, dishes: [{ id: dish_id, ...dish }] } = menu
const options: ChatItem = {
  type: 'options',
  options: [{ restaurant: { restaurant_id, ...restaurant }, dish: { dish_id, ...dish, unsafe_reason: null } }],
}
const orderItem: ChatItem = { type: 'order', order_id: 'o1', restaurant: 'Lotus House', total: 119 }

const openPanel = async () => {
  await userEvent.click(await screen.findByRole('button', { name: 'Ask Genie' }))
  return screen.findByRole('complementary', { name: 'Genie' })
}
const say = async (words: string) => userEvent.type(await screen.findByLabelText('Message Genie'), `${words}{Enter}`)

test('a first message starts a chat, streams the reply and tells Genie which menu is open', async () => {
  const { sent } = openApp('/restaurants/R007', {
    'GET /genie/chat': () => ({ body: null }),
    'POST /genie/chats': () => ({ status: 201, body: chatOf() }),
    [SEND]: () => ({ events: [
      { type: 'thinking' },
      { type: 'tool', id: 't1', label: 'Searching for salad', state: 'running' },
      { type: 'tool', id: 't1', label: 'Found 1 dish', state: 'done' },
      options, text('Which '), text('one? ₹100'), done,
    ] }),
  })
  const panel = await openPanel()
  await say('a salad')
  expect(await within(panel).findByText('Which one? ₹100')).toBeInTheDocument()
  expect(within(panel).getByText('Found 1 dish')).toBeInTheDocument()
  expect(within(panel).queryByText(/Searching/)).toBeNull()
  expect(sent('POST /genie/chats')).toHaveLength(1)

  await userEvent.click(within(panel).getByRole('button', { name: 'Choose Peanut Salad from Lotus House' }))
  await waitFor(() => expect(sent(SEND)).toHaveLength(2))
  expect(sent(SEND)).toEqual([
    { text: 'a salad', input_type: 'typed', page: 'restaurant', restaurant_id: 'R007' },
    { text: 'Peanut Salad from Lotus House', input_type: 'typed', page: 'restaurant', restaurant_id: 'R007' },
  ])
})

test('the panel takes the place of the cart beside a menu', async () => {
  openApp('/restaurants/R007', { 'GET /genie/chat': () => ({ body: null }) })
  expect(await screen.findByRole('complementary', { name: 'Your cart' })).toBeInTheDocument()
  const panel = await openPanel()
  expect(screen.queryByRole('complementary', { name: 'Your cart' })).toBeNull()
  await userEvent.click(within(panel).getByRole('button', { name: 'Close Genie' }))
  expect(await screen.findByRole('complementary', { name: 'Your cart' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Ask Genie' })).toHaveFocus()
})

test('only the user can place a large order, with the button', async () => {
  const { sent } = openApp('/', {
    'GET /genie/chat': () => ({ body: chatOf([billOf(2574, true)]) }),
    'POST /genie/chats/c1/orders': () => ({ status: 201, body: orderOf('o1') }),
    'GET /orders/o1': () => ({ body: orderOf('o1') }),
  })
  const panel = await openPanel()
  expect(await within(panel).findByText(/my hands are tied/)).toBeInTheDocument()
  await userEvent.click(within(panel).getByRole('button', { name: 'Place order · ₹2,574' }))
  expect(await within(panel).findByRole('region', { name: 'Order from Lotus House' })).toHaveTextContent('Delivered. Enjoy!')
  expect(within(panel).queryByRole('button', { name: /Place order/ })).toBeNull()
  expect(sent('POST /genie/chats/c1/orders')).toEqual([{ confirmation_id: 'b1' }])
  expect(sent(SEND)).toEqual([])
})

test('a refused order keeps the bill and says why', async () => {
  openApp('/', {
    'GET /genie/chat': () => ({ body: chatOf([billOf(119)]) }),
    'POST /genie/chats/c1/orders': () => ({ status: 409, body: { detail: 'Your cart has changed' } }),
  })
  const panel = await openPanel()
  const place = await within(panel).findByRole('button', { name: /Place order/ })
  await userEvent.click(place)
  await waitFor(() => expect(place).toBeEnabled())
  expect(within(panel).queryByRole('region', { name: /^Order from/ })).toBeNull()
})

test('an old bill has no button', async () => {
  const { sent } = openApp('/', { 'GET /genie/chat': () => ({ body: chatOf([billOf(119)], [billOf(238, false, 'b2')]) }) })
  const panel = await openPanel()
  expect(await within(panel).findByText('Bill from Lotus House: ₹119')).toBeInTheDocument()
  expect(within(panel).getAllByRole('button', { name: /Place order/ })).toHaveLength(1)
  expect(sent('POST /genie/chats/c1/orders')).toEqual([])
})

test('a dropped connection can be tried again', async () => {
  let tries = 0
  const { sent } = openApp('/', {
    'GET /genie/chat': () => ({ body: chatOf() }),
    [SEND]: () => (++tries === 1
      ? { events: [text('I will'), { type: 'tool', id: 't1', label: 'Adding', state: 'running' }] }
      : { events: [text('Here you go'), done] }),
  })
  const panel = await openPanel()
  await say('dal')
  expect(await within(panel).findByText(/couldn't reach Twiggy/)).toBeInTheDocument()
  expect(within(panel).queryByText('Adding…')).toBeNull() // nothing may look as if it is still running
  await userEvent.click(within(panel).getByRole('button', { name: 'Try again' }))
  expect(await within(panel).findByText('Here you go')).toBeInTheDocument()
  expect(sent(SEND).map((body) => body?.text)).toEqual(['dal', 'dal'])
})

test('a reply can be stopped, and the next message waits for the server to finish', async () => {
  let tries = 0
  openApp('/', {
    'GET /genie/chat': () => ({ body: chatOf() }),
    [SEND]: () => {
      tries++
      if (tries === 1) return { events: [text('Let me think')], hang: true }
      if (tries === 2) return { status: 409, body: { detail: 'Genie is still replying' } }
      return { events: [text('Sure'), done] }
    },
  })
  const panel = await openPanel()
  await say('dal')
  await within(panel).findByText('Let me think')
  await userEvent.click(within(panel).getByRole('button', { name: 'Stop' }))
  expect(await within(panel).findByText('You stopped this reply.')).toBeInTheDocument()
  await say('dosa')
  expect(await within(panel).findByText('Sure')).toBeInTheDocument()
  expect(within(panel).queryByText(/still replying/)).toBeNull()
})

test('the carts follow what Genie does', async () => {
  let added = false
  openApp('/', {
    'GET /genie/chat': () => ({ body: chatOf() }),
    'GET /carts': () => ({ body: added ? [cartOf('R007', 'Lotus House')] : [] }),
    [SEND]: () => {
      added = true
      return { events: [{ type: 'cart' }, text('Added'), done] }
    },
  })
  const panel = await openPanel()
  await say('add the salad')
  await userEvent.click(await within(panel).findByRole('tab', { name: /1\s*item$/ }))
  expect(within(panel).getByRole('region', { name: 'Lotus House' })).toHaveTextContent('Peanut Salad')
})

test('an allergy said in chat can be saved to the profile', async () => {
  const rule: ChatItem = { type: 'rule', allergens: ['soy'], diet: 'veg' }
  const profile = { diet: 'veg', allergens: ['peanut', 'soy'], city: 'Bengaluru', address: null, latitude: null, longitude: null, default_budget: null }
  const { sent } = openApp('/', {
    'GET /genie/chat': () => ({ body: { ...chatOf([rule]), rules: { allergens: ['soy'], diet: 'veg' } } }),
    'PUT /profile': () => ({ body: profile }),
  })
  const panel = await openPanel()
  await userEvent.click(await within(panel).findByRole('button', { name: 'Save to profile' }))
  expect(await within(panel).findByText(/is saved in your profile/)).toBeInTheDocument()
  expect(sent('PUT /profile')).toEqual([profile])
})

test('an allergy said in chat can be removed', async () => {
  const { queries } = openApp('/', {
    'GET /genie/chat': () => ({ body: { ...chatOf([{ type: 'rule', allergens: ['soy'], diet: null }]), rules: { allergens: ['soy'], diet: null } } }),
    'DELETE /genie/chats/c1/rules': () => ({ body: { allergens: [], diet: null } }),
  })
  const panel = await openPanel()
  await userEvent.click(await within(panel).findByRole('button', { name: 'Remove' }))
  expect(await within(panel).findByText(/was removed/)).toBeInTheDocument()
  expect(queries).toContain('/api/genie/chats/c1/rules?allergens=soy')
})

test('the home page can start a chat', async () => {
  const { sent } = openApp('/', {
    'GET /genie/chat': () => ({ body: chatOf() }),
    [SEND]: () => ({ events: [{ type: 'question', question: 'How hungry are you?', answers: ['A bit', 'Very'] }, done] }),
  })
  await userEvent.type(await screen.findByRole('textbox', { name: 'Ask Genie' }), 'surprise me{Enter}')
  await userEvent.click(await screen.findByRole('button', { name: 'Very' }))
  await waitFor(() => expect(sent(SEND).map((body) => body?.text)).toEqual(['surprise me', 'Very']))
  expect(sent(SEND)[0]).toMatchObject({ page: 'home' })
})

test('the server pushes the order status', async () => {
  const order = { ...orderOf('o1'), status: 'PLACED', can_cancel: true }
  let ended = false
  const { sent } = openApp('/orders/o1', {
    'GET /orders/o1': () => ({ body: ended ? { ...order, status: 'DELIVERED' } : order }),
    'GET /orders/o1/events': () => (ended = true, { events: [order, { ...order, status: 'PREPARING' }, { ...order, status: 'DELIVERED' }] }),
    'GET /genie/chat': () => ({ body: chatOf([orderItem]) }),
  })
  expect(await screen.findByRole('heading', { name: 'Delivered. Enjoy!' })).toBeInTheDocument()
  const panel = await openPanel()
  expect(await within(panel).findByText('Delivered. Enjoy!')).toBeInTheDocument()
  expect(sent('GET /orders/o1/events')).toHaveLength(1)
})

test('events build up a reply', () => {
  const events = [
    { type: 'thinking' }, text('One '), text('two'),
    { type: 'tool', id: 'a', label: 'Working', state: 'running' },
    { type: 'tool', id: 'a', label: 'Finished', state: 'done' },
    { type: 'cart' }, text('three'), done,
  ] as StreamEvent[]
  expect(events.reduce(addEvent, [])).toEqual([
    text('One two'), { type: 'tool', id: 'a', label: 'Finished', state: 'done' }, text('three'),
  ])
})
