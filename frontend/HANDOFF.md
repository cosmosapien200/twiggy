# Backend handoff for the frontend

Everything you need to build Twiggy's web app against the existing backend. Twiggy is a food delivery app: people pick a restaurant, fill a cart, confirm a bill and track the order.

**Read these too:**
- [README.md](README.md): how to run the web app, and where things are.
- [REQUIREMENTS.md](REQUIREMENTS.md): required behaviour for unsafe food. Don't skip it.
- [REDESIGN.md](REDESIGN.md): the agreed look and layout, including Genie.
- [DESIGN_DECISIONS.md](../DESIGN_DECISIONS.md): decision 9 is the frontend stack, decision 12 is unsafe food.

**The live API docs are the source of truth** for fields and types: http://localhost:8000/docs, or `/openapi.json`. If this file disagrees with them, trust them and fix this file.

## Scope

Build now: sign-up, login, guest access, profile, search, menu, cart, order preview, order tracking and order history.

The Genie chat agent has its own events: see [Genie](#genie). If something needs a backend change, say so instead of working around it.

## Stack

React, Vite, TypeScript, Tailwind, shadcn/ui and TanStack Query, with Bun for packages. This is already decided. The app goes in `frontend/`.

## Connect to the API

Start the backend by following [backend/README.md](../backend/README.md). It runs at `http://localhost:8000`, and every path starts with `/api`.

**The backend has no CORS setup**, so the browser blocks direct calls from another port. Call relative paths such as `/api/carts`, and proxy them in `vite.config.ts`:

```ts
server: { proxy: { '/api': 'http://localhost:8000' } }
```

Generate the types instead of writing them by hand:

```bash
bunx openapi-typescript http://localhost:8000/openapi.json -o src/api/schema.d.ts
```

The generated types don't include the error bodies described under [Errors](#errors).

## Login

- Sign-up, login and guest all return `{ "token", "expires_at" }`. Send the token as `Authorization: Bearer <token>`.
- Tokens last 30 days. There is no refresh: on any 401 outside the login form, delete the saved token and go to the login screen.
- Every user has a profile from the start, so sign-up and guest both need one.
- Give "Continue as guest" a prominent place. Reviewers must be able to try the app without an account. A guest can't be turned into a registered user later.
- `POST /api/eval/token` is for the contest's tests. Don't use it in the app.

## Endpoints

All need a token except those marked public.

| Endpoint | Send | Returns |
|---|---|---|
| `POST /api/auth/signup` (public) | `email`, `password` (8 to 128 characters), `profile` | 201, token |
| `POST /api/auth/login` (public) | `email`, `password` | Token |
| `POST /api/auth/guest` (public) | `profile` | 201, token |
| `GET /api/auth/me` | | `id`, `kind` (`registered`, `guest` or `eval`), `email` or null |
| `POST /api/auth/logout` | | 204, no body |
| `GET /api/profile` | | Profile |
| `PUT /api/profile` | The **whole** profile | Profile |
| `GET /api/restaurants` | Query parameters, see [Search](#search) | Dishes grouped by restaurant |
| `GET /api/restaurants/dish-types` | | Kinds of dish the user can order now, each with `name` and how many `restaurants` sell it |
| `GET /api/restaurants/{restaurant_id}/menu` | | `restaurant` and all its available `dishes` |
| `GET /api/carts` | | List of carts |
| `DELETE /api/carts/{restaurant_id}` | | List of carts |
| `POST /api/carts/items` | `dish_id`, `quantity` (default 1), `accept_warning` (optional) | List of carts |
| `PUT /api/carts/items/{dish_id}` | `quantity`, `accept_warning` (optional) | List of carts |
| `DELETE /api/carts/items/{dish_id}` | | List of carts |
| `POST /api/orders/preview` | `restaurant_id`, `coupon_code` (both optional) | Preview with `confirmation_id` |
| `POST /api/orders` | `confirmation_id` | 201, order |
| `GET /api/orders` | | Latest 20 orders, newest first |
| `GET /api/orders/{order_id}` | | Order |
| `POST /api/orders/{order_id}/cancel` | | Order |
| `GET /api/health` (public) | | `{ "status": "ok" }` |

Every cart change returns all of the user's carts, so put the response straight into the query cache instead of fetching again.

## Conventions

- **Money** is in rupees and may have decimals. Show what the API sends. Never work out totals, fees or discounts in the frontend. Delivery is free for now, but a fee can come back, so keep showing it.
- **Times** are ISO 8601 in UTC. Show them in the user's time zone.
- **Names and descriptions are untrusted.** Some contain fake instructions on purpose. Render them as plain text, never as HTML.
- **There are no images** in the data. The app has a few photos for each kind of dish in `src/assets/dishes`, and picks one by the dish's id, so a dish always looks the same. A kind with no photo gets a drawing. The page says that photos show the kind of dish, not the restaurant's own.
- **Ids** of restaurants and dishes are text, such as `R001` and `D0001`. They come from the contest's dataset.

## Profile

```json
{
  "diet": "nonveg",
  "allergens": ["peanut"],
  "city": "Bengaluru",
  "address": null,
  "latitude": null,
  "longitude": null,
  "default_budget": 300
}
```

- `diet`: `veg`, `jain`, `eggetarian` or `nonveg`.
- `allergens` is required. Send `[]` for none, but make the user choose, so nobody skips the question by accident. Use these fixed options: `celery`, `coconut`, `dairy`, `egg`, `fish`, `gluten`, `lupin`, `mustard`, `peanut`, `sesame`, `shellfish`, `soy`, `sulphite`, `tree_nut`.
- `city`: Ahmedabad, Bengaluru, Chandigarh, Chennai, Delhi, Gurugram, Hyderabad, Jaipur, Kochi, Kolkata, Lucknow, Mumbai, Noida or Pune. No endpoint lists them, so keep them in one constant. **Only Bengaluru, Chennai, Delhi, Hyderabad, Mumbai and Pune have restaurants** in the contest's dataset, so list those first and default to one of them.
- `latitude` and `longitude` go together or not at all. Without them, distance is measured from the city centre.
- `default_budget` is in whole rupees, and optional.
- `PUT` replaces everything: a field you leave out is cleared.
- After a profile change, refetch the search, menu and cart. What is safe, the distances and the fees may all have changed.

## Search

`GET /api/restaurants` with any of these. With none, it lists the best rated open restaurants.

| Parameter | Meaning |
|---|---|
| `query` | Part of a dish or restaurant name |
| `dish` | Part of a **dish** name. Unlike `query`, it ignores restaurant names, so "biryani" doesn't find a dessert shop called Biryani Express |
| `cuisine` | Exact name, in any case: Biryani, Chinese, Desserts, Healthy, North Indian, Seafood, South Indian or Street Food in the current data |
| `diet` | Only dishes that fit `nonveg` (everything), `eggetarian`, `veg` or `jain`. Without it, the profile's diet applies. If it is looser than the profile's, dishes outside the user's diet come back with an `unsafe_reason`, but never ones with their allergens |
| `veg_only`, `jain_only` | `true` for vegetarian or Jain dishes only |
| `avoid_allergens` | More allergens to avoid in this search. Repeat it for each one. The profile's always apply |
| `min_rating` | The **restaurant's** rating, 0 to 5 |
| `min_spice`, `max_spice` | 0 (not spicy) to 5 (hottest) |
| `max_total` | Most to pay for one portion, **including delivery and automatic offers** |
| `max_eta_minutes` | Longest delivery time |
| `include_closed` | Default `false` |
| `include_unsafe` | Default `false`. For the "Show dishes that aren't safe for me" switch |
| `sort_by` | `rating` (default), `distance`, `eta` or `price`. The app asks for `distance` |
| `limit` | Restaurants to return: 1 to 50, default 10. There are no further pages |

Leave empty filters out: an empty `query` is an error. Wait for a pause in typing before searching.

```json
{
  "matching_restaurants": 16,
  "hidden_unsafe": 3,
  "hidden_reasons": ["It contains peanut"],
  "results": [
    {
      "restaurant": {
        "id": "R036",
        "name": "Saffron Kitchen Indiranagar",
        "description": "North Indian and Italian favourites, made to order.",
        "city": "Bengaluru",
        "area": "Indiranagar",
        "cuisine": "North Indian",
        "price_band": 2,
        "rating": 4.7,
        "is_open": true,
        "open_hours": "10:00-23:00",
        "distance_km": 0.2,
        "delivery_fee": 0.0
      },
      "dishes": [
        {
          "id": "D0880",
          "name": "Jain Paneer Masala",
          "description": "Our jain paneer masala, cooked fresh.",
          "cuisine": "North Indian",
          "food_type": "veg",
          "is_jain": true,
          "allergens": ["dairy"],
          "allergens_known": true,
          "spice_level": 2,
          "price": 244.0,
          "rating": 4.6,
          "eta_minutes": 24,
          "unsafe_reason": null,
          "total": 244.0
        }
      ],
      "matching_dishes": 4,
      "from_price": 244.0,
      "from_minutes": 24
    }
  ]
}
```

- Each result has at most 5 dishes. `matching_dishes` is the full count, so link to the menu for the rest.
- `from_price` and `from_minutes` are the lowest price and shortest delivery time among **all** the matching dishes.
- `GET /api/restaurants/dish-types` leaves out any kind of dish the user can't order now, so a shortcut never leads to an empty page. Ask for it again after a profile change.
- `total` is what one portion costs with delivery and automatic offers. Label it clearly, such as "₹244 delivered".
- Menu dishes have the same fields except `total`.
- `food_type` is `veg`, `egg` or `nonveg`.
- If `allergens_known` is false, say "Allergens not confirmed". Never show it as "no allergens".
- `price_band` goes from 1 (cheapest) to 4 (priciest). `open_hours` is in Indian time and can run past midnight, such as `18:00-02:00`. It is only for display: `is_open` alone decides whether the restaurant takes orders, so it can be open outside its hours.
- These can be null: `description`, `area`, `price_band`, `open_hours`, `rating`, `spice_level` and `delivery_fee`. A null `delivery_fee` means the restaurant is too far to deliver, which only a menu can show.
- If a restaurant is closed, dishes can still be added, but not ordered: say so on the menu, and disable checkout in the cart. If it is too far away, disable "Add".

## Carts

A user has one cart for each restaurant they picked dishes from. Each is ordered separately. `GET /api/carts` returns a list of these, the last changed first:

```json
{
  "restaurant": { "id": "R045", "name": "Marigold House Jayanagar", "is_open": true },
  "items": [
    {
      "dish_id": "D1120",
      "name": "Thai Peanut Salad",
      "quantity": 2,
      "unit_price": 219.0,
      "line_total": 438.0,
      "unsafe_reason": "It contains peanut",
      "needs_confirmation": false
    }
  ],
  "item_total": 438.0
}
```

- A cart with nothing in it isn't in the list, so a user with no dishes gets `[]`.
- `item_total` leaves out delivery and offers. Only the preview has the final bill.
- `POST` **adds** to the quantity already there. `PUT` **sets** it. To remove a dish, use `DELETE`, because 0 is refused.
- At most 1,000 of each dish.
- **Adding a dish** puts it in its own restaurant's cart. Nothing has to be cleared, so don't ask.
- **Order on screen:** the list's order changes with every edit. Keep the restaurants where they were while someone changes a quantity.

### Unsafe dishes

If `unsafe_reason` isn't null, show the popup first, then send that exact text as `accept_warning`:

```json
{ "dish_id": "D1120", "quantity": 2, "accept_warning": "It contains peanut" }
```

Without it, or if the warning has changed since, the API returns 422. Show the popup again with the new `warning`:

```json
{
  "detail": "Thai Peanut Salad isn't safe for you. It contains peanut.",
  "dish_id": "D1120",
  "warning": "It contains peanut"
}
```

Once accepted, quantity changes don't ask again. Compare text only to `null`. Don't parse it, because the wording can change.

## Ordering

1. **Preview:** `POST /api/orders/preview` with the `restaurant_id` when the user opens checkout. Without it, the API picks the cart changed last, so always send it. Show everything it returns.
2. **Place:** `POST /api/orders` with the `confirmation_id`, only when the user presses "Place order".

```json
{
  "confirmation_id": "d546ab74-b0a9-4363-ae5b-240939795bcd",
  "expires_at": "2026-12-21T08:52:01.822841Z",
  "restaurant": "Marigold House Jayanagar",
  "items": [
    {
      "dish_id": "D1120",
      "name": "Thai Peanut Salad",
      "quantity": 2,
      "unit_price": 219.0,
      "line_total": 438.0,
      "warning": "It contains peanut"
    }
  ],
  "bill": {
    "item_total": 438.0,
    "delivery_fee": 0.0,
    "discount": 0.0,
    "offer": null,
    "total": 438.0
  },
  "delivery_address": "Bengaluru",
  "eta_minutes": 26,
  "budget": 300,
  "budget_raised_from": null,
  "over_budget_by": 138.0,
  "is_large": false,
  "cheaper_coupons": []
}
```

- A confirmation id works once, lasts 10 minutes, and stops working if the cart, address or delivery fee changes. If placing returns 409, show the message and make a new preview. **Never place the new one automatically**: the bill may be different, so the user must confirm it.
- Disable "Place order" while the request runs. Don't retry it automatically. If the connection drops, check `GET /api/orders` before letting the user try again.
- **Coupons are off for now.** `cheaper_coupons` is always empty, and any `coupon_code` gets a 422. The web app hides them with `COUPONS_ENABLED` in `src/lib/offers.ts`. The next point applies when they are back.
- Coupons: preview again with `coupon_code`. A coupon replaces the automatic offer, so the bill can go up. If one is refused, keep showing the earlier bill. `cheaper_coupons` lists those that would lower this bill, cheapest first, with the new total. One with `works_once` can't be used on a second cart. No endpoint lists every coupon. There are three: `TWIGGY50`, `FLAT75` and `BIRYANI20`.
- `budget` is what the user last told an agent, or else their default budget. It can be null. `over_budget_by` is 0 within it. `budget_raised_from` is the earlier budget if an agent raised it for this order, or else null: Genie's bill card must show that. Here both are only a notice: pressing "Place order" still works. Agents are refused.
- `is_large` means the total is above ₹2,000. AI agents must then ask the user twice. Pressing "Place order" here is enough.
- `delivery_address` is just the city if the profile has no address. Prompt the user to add one.
- Placing empties that restaurant's cart, so refresh the list. The other carts and their bills aren't affected.

## Tracking

An order has `id`, `status`, `can_cancel`, `restaurant_id`, `restaurant`, `items`, `bill`, `delivery_address`, `eta_minutes`, `placed_at` and `cancelled_at`. The items and bill look the same as in the preview.

`PLACED` → `ACCEPTED` (20 s) → `PREPARING` (1 min) → `OUT_FOR_DELIVERY` (2 min) → `DELIVERED` (3 min), or `CANCELLED`.

- **Don't count down from `eta_minutes`.** It is the estimate from checkout, and never changes. The simulator always delivers in 3 minutes. Show the status, and a note that deliveries are sped up for the demo.
- Show "Cancel" only when `can_cancel` is true. It can still fail with a 409 if the order has just left, so refetch then.
- **Follow an order:** `GET /api/orders/{id}/events` streams the order now and at each change of status, and ends when it is delivered or cancelled. Read it like Genie's replies.
- **Don't poll.** The app uses that stream through `useOrder`. The hosted database has limited free hours, and constant polling could use them up and take the demo down.

## Genie

| Endpoint | Does |
|---|---|
| `GET /api/genie/chat` | The latest chat with its messages, or `null` |
| `POST /api/genie/chats` | Starts a new chat |
| `POST /api/genie/chats/{id}/messages` | Sends `{text, input_type, page, restaurant_id}` and streams the reply |
| `POST /api/genie/transcripts` | Turns a recording into `{text}`. The body is the audio itself, as WebM, MP4 or Ogg: at most 1 MB and 30 seconds |
| `POST /api/genie/chats/{id}/speech` | The latest reply as an MP3 |
| `POST /api/genie/chats/{id}/orders` | The "Place order" button: `{confirmation_id}` |
| `DELETE /api/genie/chats/{id}/rules?allergens=peanut&diet=veg` | Removes exactly those rules from this chat |

**Voice:** send the transcript as a message with `input_type: "tap"`, or `"hands_free"` if the microphone stays on. A hands-free reply can include a `goodbye` event, which isn't saved: once the reply has been spoken, turn the microphone off. A `tool` event's `name` says which tool it is, so that Genie can say something fitting while he works. It is null in older chats. After `done`, get the speech and play it. It answers 404 if the latest message wasn't spoken. **422** means nothing was heard, **429** that a limit was reached, and **503** that voice isn't working: show `detail`, and let the user type. Phones only play sound later if the same player was started during a tap, so `useSpeaker` does that first.

**Reading a stream:** use `fetch`, because `EventSource` can't send the token. Each `data:` line is one JSON event with a `type`. Ignore lines that start with `:`. To stop a reply, abort the request.

| `type` | What to do |
|---|---|
| `thinking` | Show "Thinking…" until something else arrives. If `busy` is true, say that Genie is waiting because many people are ordering |
| `text` | Add it to the text before it |
| `tool` | Show `label`. The same `id` comes again with its final `state` |
| `options` | Dish cards |
| `question` | The question, with a button for each answer. Send the pressed one as a message |
| `bill` | The bill and a "Place order" button. If `is_large`, the button must ask "Are you sure?" before it orders |
| `rule` | "Save to profile" (`PUT /api/profile`) and "Remove" (the `DELETE` above) |
| `order` | A tracking card. Get its status by `order_id` |
| `cart` | Load the carts again |
| `stopped` | The user stopped this reply |
| `error` | The message, and "Try again", which sends the same text again |
| `done` | The reply is saved, and another message can be sent |

A saved message has the same things in `items`, except `thinking`, `cart` and `done`, with the text already joined.

- **409** when sending means Genie is still replying. **429** means this user has sent 8 messages in the last minute: show `detail`. **503** means no model is set up.
- Saved bills may have expired or been ordered. The button's route then answers 409 with the reason.
- Build bills and prices only from these events, never from Genie's text.

## Errors

`detail` is a sentence you can show the user, except in validation errors, where it is a list:

```json
{ "detail": "Your cart is empty" }
```

```json
{
  "detail": [
    {
      "type": "string_too_short",
      "loc": ["body", "password"],
      "msg": "String should have at least 8 characters"
    }
  ]
}
```

| Status | Meaning | What to do |
|---|---|---|
| 401 | Not logged in, or a wrong email or password | See [Login](#login) |
| 404 | It doesn't exist, or belongs to someone else | Show "not found" |
| 409 | Valid, but not possible right now: closed, too far, cart changed, already placed, email taken | Show `detail` and refetch |
| 422 with `warning` | An unsafe dish needs confirming | Show the popup |
| 422 with a list | A field is wrong | Show each `msg` beside the field named last in `loc` |
| 422 with a sentence | An unknown city or coupon | Show `detail` |
| 429 | Too many messages to Genie in a minute | Show `detail` |

There are no error codes, so don't make decisions by matching the text in `detail`.

## Screens

| Screen | Must handle |
|---|---|
| Welcome | Sign up, log in, continue as guest |
| Home | Dish pictures, last order, restaurants nearby |
| Results | Filters, sorting, no results, unsafe switch and tags |
| Menu | Closed or too far, unsafe tags, unconfirmed allergens |
| Cart | Empty, quantities, a dish that needs confirming, a closed restaurant |
| Checkout | Full bill, warnings, over budget, expired preview |
| Tracking | Every status, cancelling, demo speed note |
| Orders | Past orders, none yet |
| Profile | Every field, with allergies easy to find and change |

Every screen needs loading and error states, and has to work on a phone and with a keyboard.

## Before calling it done

- [x] Every item in [REQUIREMENTS.md](REQUIREMENTS.md) is built and tested.
- [x] A guest can go from the welcome screen to a delivered order.
- [x] A user allergic to peanut sees the tag and popup, and "Cancel" adds nothing.
- [x] After adding a new allergy, a dish already in the cart asks for confirmation again.
- [x] Double-clicking "Place order" creates one order.
- [x] Changing the cart in another tab during checkout leads to a new preview, not a new order.
