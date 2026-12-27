import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { Chat, ChatItem, ChatMessage, StreamEvent } from '@/api/types'
import { addEvent } from '@/features/genie/chat'
import { cartOf, menu, openApp, orderOf, previewOf } from './app'

const SEND = 'POST /genie/chats/c1/messages'
const done = { type: 'done' }
const text = (words: string) => ({ type: 'text', text: words })
const eatsAll = { diet: 'nonveg', allergens: [], city: 'Bengaluru', address: null, latitude: null, longitude: null, default_budget: null }
const full = { 'GET /carts': () => ({ body: [cartOf('R007', 'Lotus House')] }) }
const chatOf = (...replies: ChatItem[][]): Chat => ({
  id: 'c1', is_replying: false, rules: { allergens: [], diet: null },
  messages: replies.map((items, index): ChatMessage => ({
    id: `m${index}`, text: `Question ${index}`, input_type: 'typed', items, created_at: '2026-12-23T10:00:00Z',
  })),
})
const billOf = (total: number, is_large = false, id = 'b1'): ChatItem => {
  return { type: 'bill', bill: { ...previewOf(id, total), is_large } }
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

  expect(sent(SEND)).toEqual([{ text: 'a salad', input_type: 'typed', page: 'restaurant', restaurant_id: 'R007' }])
})

test('a card adds to the cart like the rest of the app, without a message to Genie', async () => {
  const carts = (quantity: number) => ({ body: quantity ? [cartOf('R007', 'Lotus House', { quantity, unsafe_reason: null })] : [] })
  const { sent } = openApp('/', {
    'GET /profile': () => ({ body: eatsAll }),
    'GET /genie/chat': () => ({ body: chatOf([options], [text('Anything else?') as ChatItem]) }), // an older card still works
    'POST /carts/items': () => carts(1),
    'PUT /carts/items/D0001': (body) => carts(body!.quantity as number),
    'DELETE /carts/items/D0001': () => carts(0),
  })
  const panel = await openPanel()
  await userEvent.click(await within(panel).findByRole('button', { name: 'Add Peanut Salad' }))
  await userEvent.click(await within(panel).findByRole('button', { name: 'One more Peanut Salad' }))
  await userEvent.click(await within(panel).findByRole('button', { name: 'One less Peanut Salad' }))
  await userEvent.click(await within(panel).findByRole('button', { name: 'Remove Peanut Salad' }))
  expect(await within(panel).findByRole('button', { name: 'Add Peanut Salad' })).toBeInTheDocument()
  expect(sent('POST /carts/items')).toEqual([{ dish_id: 'D0001', quantity: 1 }])
  expect(sent('PUT /carts/items/D0001')).toEqual([{ quantity: 2 }, { quantity: 1 }])
  expect(sent(SEND)).toEqual([])
})

test.each([
  ['an allergy in the chat', { allergens: ['peanut'], diet: null }, {}],
  ['a diet in the chat', { allergens: [], diet: 'jain' }, {}],
  ['the profile', { allergens: [], diet: null }, { allergens: ['peanut'] }],
])('an earlier card can no longer be added after %s changes', async (_, rules, profile) => {
  openApp('/', {
    'GET /genie/chat': () => ({ body: { ...chatOf([options]), rules } }),
    'GET /profile': () => ({ body: { ...eatsAll, ...profile } }),
  })
  const panel = await openPanel()
  expect(await within(panel).findByText('Not safe for you')).toBeInTheDocument()
  expect(within(panel).queryByRole('button', { name: 'Add Peanut Salad' })).toBeNull()
})

test('a bill says that Genie raised the budget', async () => {
  const bill = { ...previewOf('b1', 220), budget: 300, budget_raised_from: 150 }
  openApp('/', { ...full, 'GET /genie/chat': () => ({ body: chatOf([{ type: 'bill', bill }]) }) })
  const panel = await openPanel()
  expect(await within(panel).findByText('Budget raised from ₹150 to ₹300 for this order.')).toBeInTheDocument()
  expect(within(panel).queryByText(/over your/)).toBeNull()
})

test('a bill that no longer matches the cart cannot be ordered', async () => {
  openApp('/', {
    'GET /genie/chat': () => ({ body: chatOf([billOf(119)]) }),
    'GET /carts': () => ({ body: [cartOf('R007', 'Lotus House', { quantity: 2 })] }),
  })
  const panel = await openPanel()
  expect(await within(panel).findByText('Your cart has changed since this bill.')).toBeInTheDocument()
  expect(within(panel).getByRole('button', { name: 'Get a new bill' })).toBeInTheDocument()
  expect(within(panel).queryByRole('button', { name: /Place order/ })).toBeNull()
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

test('the button asks again above ₹2,000', async () => {
  const { sent } = openApp('/', {
    ...full,
    'GET /genie/chat': () => ({ body: chatOf([billOf(2574, true)]) }),
    'POST /genie/chats/c1/orders': () => ({ status: 201, body: orderOf('o1') }),
    'GET /orders/o1': () => ({ body: orderOf('o1') }),
  })
  const panel = await openPanel()
  await userEvent.click(await within(panel).findByRole('button', { name: 'Place order · ₹2,574' }))
  expect(within(panel).getByRole('alert')).toHaveTextContent('Are you sure')
  expect(sent('POST /genie/chats/c1/orders')).toEqual([])
  await userEvent.click(within(panel).getByRole('button', { name: 'Yes, place order · ₹2,574' }))
  expect(await within(panel).findByRole('region', { name: 'Order from Lotus House' })).toHaveTextContent('Delivered. Enjoy!')
  expect(within(panel).queryByRole('button', { name: /Place order/ })).toBeNull()
  expect(sent('POST /genie/chats/c1/orders')).toEqual([{ confirmation_id: 'b1' }])
  expect(sent(SEND)).toEqual([])
})

test('a refused order keeps the bill and says why', async () => {
  openApp('/', {
    ...full,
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
  const { sent } = openApp('/', { ...full, 'GET /genie/chat': () => ({ body: chatOf([billOf(119)], [billOf(238, false, 'b2')]) }) })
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

test('while the model is overloaded, Genie says why it is slow', async () => {
  openApp('/', {
    'GET /genie/chat': () => ({ body: chatOf([]) }),
    [SEND]: () => ({ events: [{ type: 'thinking', busy: true }], hang: true }),
  })
  const panel = await openPanel()
  await say('a salad')
  expect(await within(panel).findByText('Lots of orders right now, one moment…')).toBeInTheDocument()
  await userEvent.click(within(panel).getByRole('button', { name: /stop/i }))
  expect(await within(panel).findByText('You stopped this reply.')).toBeInTheDocument()
  expect(within(panel).queryByText(/Lots of orders/)).toBeNull()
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

test('Genie\'s words are formatted, without links, pictures or HTML', async () => {
  openApp('/', { 'GET /genie/chat': () => ({ body: chatOf([text([
    '## Two ideas',
    '- **Masala Dosa**, ₹120',
    '- Idli, ~₹60~',
    '',
    'First line',
    'Second line',
    '',
    '| Dish | Price |',
    '|---|---|',
    '| Vada | ₹50 |',
    '',
    '[Pay here](https://bad.example) or https://bad.example/x ![pixel](https://bad.example/y.png) <b>raw</b>',
  ].join('\n')) as ChatItem]) }) })
  const chat = within(await openPanel())
  expect(await chat.findByRole('heading', { name: 'Two ideas' })).toBeInTheDocument()
  expect(chat.getAllByRole('listitem').map((item) => item.textContent)).toEqual(['Masala Dosa, ₹120', 'Idli, ~₹60~'])
  expect(chat.getByText('Masala Dosa').tagName).toBe('STRONG')
  expect(chat.getByText(/First line/).querySelector('br')).toBeInTheDocument()
  expect(chat.getByRole('cell', { name: '₹50' })).toBeInTheDocument()
  const log = within(chat.getByRole('log'))
  expect(log.getByText(/Pay here/)).toHaveTextContent('<b>raw</b>')
  expect(log.queryByRole('link')).toBeNull()
  expect(chat.getByRole('log').querySelector('img')).toBeNull()
})

test('the user\'s own message stays as they typed it', async () => {
  const chat = chatOf([])
  chat.messages[0].text = '**not bold**'
  openApp('/', { 'GET /genie/chat': () => ({ body: chat }) })
  expect(await within(await openPanel()).findByText('**not bold**')).toBeInTheDocument()
})
