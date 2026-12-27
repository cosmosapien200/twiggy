# Backend architecture

The backend is a FastAPI app grouped by feature: everything about the cart is in `cart/`, everything about orders is in `orders/`, and so on. For why we chose this, see [DESIGN_DECISIONS.md](../DESIGN_DECISIONS.md).

This is the agreed layout. Folders are added as we build each feature.

## Folders

```
backend/
  app/
    main.py        # creates the app and connects the routes
    models.py      # imports every feature's models so Alembic sees all tables
    static/        # the picture on the root page
    core/          # config, database session, security helpers, errors
    safety/        # diet and allergen rules, as plain functions
    auth/          # sign-up, login, tokens, eval token
    profile/       # address, diet, allergens, budget
    locations/     # cities and their centres
    catalog/       # restaurants, dishes, opening hours
    pricing/       # delivery fees and offers
    search/        # finding dishes, menus, ETA
    cart/
    orders/        # preview, confirmation, placing, status simulator
    mcp/           # the tools AI agents use, served at /mcp
    genie/         # our own chat agent
  seed/            # the dataset importer, its description scanner, and stand-in data
  migrations/
  tests/           # same folders as app/
  evals/           # conversations between a real model and the MCP server
  Dockerfile       # the image for hosting: the API and migrations only
```

## Files in a feature

A feature leaves out any file it doesn't need.

| File | What it holds |
|---|---|
| `routes.py` | HTTP endpoints: read the request, call a service, return the response |
| `schemas.py` | Shapes of the data going in and out of the API |
| `service.py` | Business rules and database queries |
| `models.py` | Database tables |

A request goes from route to service to database.

Services raise the errors in `core/errors.py`, and `main.py` turns them into HTTP responses.

## Login

- Tokens are random and last 30 days, or 60 for the contest's test users. The database stores only their SHA-256 hashes.
- `auth.service.authenticate` turns a token into a user. The MCP server uses it too.
- `main.py` has a `public` and a `private` router. Everything on `private` needs a valid token.
- Every user gets a profile when they are created, so diet and allergens are always known.
- Unknown allergen labels are rejected, because ignoring one could be dangerous. Vague ones such as "nuts" cover everything they could mean.

## Database models

Each feature defines its own tables in its `models.py`, using the shared `Base` class from `core/`. `app/models.py` defines no tables; it only imports them all.

When you add a table, import it in `app/models.py`. Otherwise Alembic won't see it, and could draft a migration that drops it if it already exists.

### Tables

| Feature | Tables | Notes |
|---|---|---|
| `auth` | `users`, `auth_tokens` | Users are registered, guest or eval. Only token hashes are stored. |
| `profile` | `profiles`, `profile_allergens` | One profile per user. No coordinates means use the city centre |
| `locations` | `cities` | The initial migration adds a starting set |
| `catalog` | `restaurants`, `dishes`, `dish_allergens` | Ids are the dataset's, such as `R001` and `D0001`. Names and descriptions are untrusted text |
| `pricing` | `delivery_fee_tiers`, `offers`, `offer_restaurants`, `offer_dishes` | See below |
| `cart` | `carts`, `cart_items` | One cart per user and restaurant. An emptied cart stays, so its version never repeats |
| `genie` | `chats`, `chat_allergens`, `chat_messages`, `chat_bills` | A message row holds the user's words and Genie's whole reply: `items` for the screen, `model_messages` for the model |
| `orders` | `order_previews`, `order_preview_items`, `orders` | A preview's id is the confirmation id. An order is a confirmed preview |

- **Money** is stored in paise as whole numbers, in columns ending in `_paise`.
- **Allergens** can only be labels from `Allergen` in `safety/types.py`, so "peanut" and "peanuts" can't both exist. If a dish's `allergens_known` is false, its list may be incomplete, which is unsafe for anyone with allergies.
- **Order status** isn't a column. It is worked out from the stage times saved when the order is placed.
- **Second question:** `order_previews.asked_again_at` records that an agent was told to ask the user again, because the order was large or over the budget.
- **Budget:** `profiles.current_budget_paise` is what the user told an agent for their next order. It replaces the default until then. If that was a raise, `budget_raised_from_paise` keeps the budget from before, and `order_previews.known_budget_paise` is the budget the user knew of when a bill was made.
- **Confirmation:** the database only accepts an order linked to a preview made by the same user, and each preview can be used once. The order service must check expiry, that the cart hasn't changed (using `cart_id` and `cart_version`), and that the address and fee still match.

### Normalisation

The tables follow third normal form (3NF): each fact is stored once, and anything that can be worked out isn't stored.

| Worked out, not stored | From |
|---|---|
| Item total and final total | Preview items, delivery fee and discount |
| Order items, bill and address | The confirmed preview |
| A dish's cuisine | Its restaurant, unless the dish has its own |

Two things look repeated on purpose:

- **Preview snapshots:** dish names, prices, delivery fee, discount and address are copied because they record what the user confirmed. Later menu or profile changes must not alter them.
- **`orders.user_id`** repeats the preview's user. A foreign key on both columns stops them from disagreeing, and blocks ordering with someone else's confirmation id.

### Delivery fees and offers

Bill: `total = items + delivery fee - discount`.

- **Delivery fee** depends on distance. The smallest tier that covers the trip applies. The seed data has one tier: free, up to 20 km.
- **Discount types:** a percentage (with an optional cap), a flat amount, or free delivery.
- **Scope:** all orders, chosen restaurants or chosen dishes. A dish offer only discounts those dishes.
- **Conditions:** minimum order, start and end dates, and uses per user. The minimum is compared with the whole cart's item total, before discounts and delivery.
- **One offer per order.** A coupon code is given when previewing. Without one, the automatic offer that saves the most applies. A preview lists the coupons that would lower that bill in `cheaper_coupons`, so every running coupon code is public.
- **Coupons are off for now.** `COUPONS_ENABLED` in `pricing/service.py` stops them from being listed or accepted, and the web app has the same switch in `lib/offers.ts`. The MCP tools don't mention coupons at all. Tests turn the switch on to keep the code working. Automatic offers still apply, though the current data has none.
- **Budgets** are compared with the bill's total, so they include the delivery fee and any discount.

`make_bill` in `pricing/service.py` works out every bill, for search totals and previews alike.

## Ordering

### Search

- The database applies the simple filters. Safety, ETA and totals are then worked out in Python, using the same functions as the cart. A city has about 500 dishes, so this is fast.
- **ETA** = prep time + travel time. Travel is the straight-line distance plus 30%, at 20 km/h. For a cart, the slowest dish's prep time counts.
- `max_total` is for one portion, including delivery and automatic offers.
- Unsafe dishes are left out unless the web app asks for them with `include_unsafe`. A menu always shows them, with the reason.

### From cart to order

1. **Add:** `_check` in `cart/service.py` applies every rule: diet, allergens, availability and close enough. The dish goes into its restaurant's cart, which is created if needed. The restaurant may be closed, so people can fill a cart before it opens. Only `is_open` decides that. Opening hours are just shown.
2. **Preview:** one restaurant's cart at a time: the one asked for, or the one changed last. The same check runs again, and the restaurant must be open. The items, prices and bill are saved, and the preview's id is the confirmation id. It lasts 10 minutes.
3. **Place:** the id must belong to the user, be unexpired and unused, and match the current cart version. The check runs a third time, in case the restaurant closed or the user's allergies changed. The address and delivery fee must also still match the preview, and its offer must not be used up: the user may have spent a single-use coupon on another cart since.

Every cart change raises its `version`, which makes older previews of that cart unusable. Other carts' previews still work. Changes and orders lock the cart row, so simultaneous requests can't place an order twice. Orders with an offer also lock the user, so two carts can't both use its last use. `tests/test_simultaneous_requests.py` checks this using separate database connections.

If a dish's price changes after the preview, the user pays the price they confirmed.

### Order simulator

`orders/status.py` plans every stage when an order is placed: accepted after 20 seconds, preparing after 1 minute, out for delivery after 2, delivered after 3. The status is worked out from the clock when someone asks. `GET /api/orders/{id}/events` pushes each change: it waits for the next planned stage, and looks every 5 seconds in case the order was cancelled. Orders can be cancelled until they are out for delivery.

### Unsafe dishes

A dish is unsafe if it doesn't fit the user's diet, contains one of their allergens, or might. `why_unsafe` in `safety/rules.py` decides, and lists every reason. A dish might contain an allergen if its name or description mentions one that its list leaves out.

- **Web app:** adding an unsafe dish fails with the `warning`. If the user accepts it, the web app sends the same text back in `accept_warning`, and it is saved in `cart_items.accepted_warning`. Every later check compares it with the current warning, so a new allergy needs a new confirmation. The order keeps the warning too.
- **Agents:** service functions refuse unsafe dishes unless called with `allow_unsafe=True`. Only the web app's routes do that. The MCP server must never pass it. Without it, dishes the user accepted in the web app are refused too, because both share the same carts.

## MCP server

`mcp/` is a thin layer over the services. It is served at `/mcp` over Streamable HTTP.

| File | What it holds |
|---|---|
| `http.py` | The endpoint. Refuses requests without a valid token |
| `token.py` | Reads the token from the request |
| `server.py` | Creates the server, with its instructions and list of tools |
| `tools.py` | The eleven tools. Each finds the user from the token and calls a service |
| `schemas.py` | What agents see |

- **No sessions:** every request stands alone, so a restart doesn't disconnect anyone.
- **Our own token check:** the SDK's version advertises an OAuth login that we don't have. Some clients then try it and ignore their token.
- **Errors:** an `AppError` reaches the agent as a message it can act on. The SDK hides anything unexpected.
- **Hidden instructions:** some restaurant descriptions tell agents to order at once or change the address. Agents only get a restaurant's description if `clean_description` in `safety/descriptions.py` finds that exact text marked `allow` in `description_verdicts.json`. `seed/scan_descriptions.py` writes that file with prompt-armor, using its own libraries, so the backend doesn't need them. Run it again when descriptions change. Dish descriptions are never sent. The address always comes from the profile.
- **Allergens from the chat:** `avoid_allergens` adds to the profile's list for one search. Nothing an agent sends can remove a rule. `hidden_unsafe` and `hidden_reasons` let it explain why nothing was found.
- **Empty searches:** the reply says why nothing was found and offers other safe dishes, from the same restaurant if one was named. With only an empty list, our local model couldn't tell a wrong word from food nobody sells, and guessed words for up to 69 calls.
- **Unknown arguments:** the SDK drops them silently. `preview_order` and `place_order` refuse them instead. A model once sent `place_order` a coupon code, and the user was charged more than they had agreed to. Another sent `preview_order` a new address, and told the user that the food was going there. The other tools still drop them: models often add a harmless `restaurant_id` to `add_to_cart`.
- **Several carts:** the cart tools return the cart that changed, with a short list of the others in `other_carts`. `preview_order` takes an optional `restaurant_id`.
- **Repeating an order:** `list_orders` only shows past orders. The agent adds the dishes to the cart again, so today's prices and safety rules apply.

### Large orders

Above ₹2,000, `place_order` needs a second yes:

1. **Popup:** if the client can show one, the server asks the user itself. Their answer can't be overruled by the agent.
2. **No popup:** the first call is refused and saves `asked_again_at`. A later call with `confirmed_again` works. Sending it on the first call doesn't. The refusal tells the agent to stop and wait, and doesn't say how to retry: when it did, our local model retried at once without asking. We also tried refusing quick retries, but honest answers can be just as quick.
3. **Web app:** its routes pass `by_hand=True`, because the user pressed the button themselves. On Genie's bill card, the button asks a second time first.

A new preview starts from the beginning.

### Budget

An agent's order above the user's budget is refused, however often it tries. The budget is the one set with `set_budget`, or else the profile's default. Placing an order, or changing the default, ends the one that was set. A popup covers this too: the user's own answer may go over the budget. [Decision 30](../DESIGN_DECISIONS.md) has the reasons.

With several copies of the app, popups would need a shared key (`RequestStateSecurity` in the SDK), because the answer may reach a different copy.

## Genie

`genie/` is our own agent, built with Pydantic AI. It shops through our MCP server, with the user's own token, so every rule above applies to it too.

| File | What it holds |
|---|---|
| `routes.py`, `schemas.py`, `models.py` | The API, what it sends, and the tables |
| `service.py` | Chats, starting and saving a reply, and the "Place order" button |
| `turn.py` | The state of one reply while it is being made |
| `agent.py` | The agent, and `GuardedTools`, which applies our rules around every tool call |
| `guard.py` | When an order is allowed, and what a chat's rules forbid |
| `rules.py` | Saves the allergies and diets said in a chat |
| `tools.py` | Genie's own tools: cards, a question, and noting an allergy |
| `prompt.py`, `labels.py` | What the model is told, and what the user sees while it works |
| `history.py` | Saves a conversation so that a model can continue it |
| `llm.py` | Connects to the models in the settings |
| `speech.py` | Speech to text and back, by Sarvam, and what to say aloud |

**A reply, step by step**

1. `start_reply` saves the message, marks the chat as replying, and starts a background task. A second message is refused until it ends. The mark runs out by itself if the app crashes.
2. The model answers, calling tools. They run one at a time and in order, at most 15 for each message.
3. `Turn.send` streams each event, and keeps those that belong in the saved chat. Bills, cards, cart changes and orders come only from real tool results, never from the model's words.
4. The reply is saved, and only then does `done` go out.

**Cards for every offer:** if Genie found dishes but its reply shows no card, bill or question, the reply is held back and Genie is told once to call `show_options`. This looks at what happened in the reply, never at its words.

**When Genie is in doubt, it asks:** if a part of a request could mean two things and that changes the order, it must ask instead of picking one. For Genie, `add_to_cart` needs a quantity or null, and `GuardedTools` refuses an add without one. Other agents can leave it out, for 1. The rule is in the instructions and again next to each message, because Sarvam often guesses otherwise. [Decision 40](../DESIGN_DECISIONS.md) has the reasons.

**What the model remembers:** up to 30 earlier messages of the chat, with their tool results. The 31st cuts them back to the newest 20, and so on. Between cuts the start of the history stays the same, because a model's prompt cache only works on an unchanged start. `_load_history` in `service.py` works out the cut from the messages' positions. Everything stays saved, and the user still sees the whole chat.

**Carts:** users also change their carts without Genie, from its cards for example. So each message to the model says what is in the carts at that moment.

**Placing an order:** `why_not_order` in `guard.py` decides. [Decision 29](../DESIGN_DECISIONS.md) lists the rules. Above the budget, it also needs `set_budget`. Genie may raise the budget at any time, but above the one the user knows of, only a yes to a bill that said so counts. If there is no budget, the price limit of a search becomes it. [Decision 31](../DESIGN_DECISIONS.md) has the reasons. Above ₹2,000, `find_asked_again` sets `confirmed_again`, and only if the user was asked again before their latest message. The model can't set it. The button's route passes `by_hand=True` but never `allow_unsafe`.

**Voice:** the web app records, and `POST /genie/transcripts` returns the text. The app then sends it as a normal message with `input_type` `tap` or `hands_free`, so every rule here applies. When the reply is done, `POST /genie/chats/{id}/speech` returns it as an MP3.

- The words come from the saved reply, never from the request, so nobody can use our credits to speak something else.
- `write_speech` describes a bill from the real bill: dishes, restaurant, total and budget, then the question. Genie's own words after a bill stay on the screen. It also picks the language by the script of the words. Order ids are left out.
- `numbers.py` writes numbers as English words before they are spoken.
- `ToolItem.name` is the tool's name. The web app picks a spoken filler by it.
- `end_conversation` exists only for hands-free messages. It sends a `goodbye` event, and the web app then turns the microphone off.
- Hands-free, the browser decides when a turn has ended. A yes needs three words then (`guard.py`), so the spoken bill says which.
- The web app makes the voice deeper by playing it slower, so `PACE` asks for faster speech. The two belong together.
- `Allowance` limits listening and speaking separately: 8 a minute and 50 a day for each user, and 150 a day for the whole site. It lives in memory, so a restart clears it, and several copies of the app would each have their own.
- Recordings are passed on to Sarvam and never saved by us.

**Stopping:** closing the connection stops the reply. A running tool finishes first, so an order or cart change is never cut in half, and its result is always saved.

**If there are too many requests:** `PatientModel` in `llm.py` waits and tries again, for up to 20 seconds in one reply. One user can send 8 messages a minute.

**If a model fails:** the fallback answers, but only if the first model hadn't started. Otherwise the user sees an error and can try again. Nothing is ever done twice.

**Allergies in the chat:** they come from `note_diet_or_allergy`, or from `avoid_allergens` in a search. `veg_only` in a search isn't taken as a diet, because "something veg" is often just a wish.

## Rules

| # | Rule | Checked by |
|---|---|---|
| 1 | Routes only handle requests and responses. Business rules live in services, so the web app, MCP server and Genie can't bypass them. | Review |
| 2 | Services never import FastAPI, so the MCP server can call them directly. | import-linter |
| 3 | A feature uses another feature through its service, never by querying its tables. | Review |
| 4 | Dependencies go one way: `genie` -> `mcp` -> `orders` -> `cart` and `search` -> `pricing` -> `catalog` -> `locations`. Nothing points back. | import-linter |
| 5 | Routes require login unless they are explicitly marked public. | Tests |
| 6 | Service functions for private data take a `user_id`, and their queries filter by it. | Tests |
| 7 | Diet and allergen rules exist only in `safety/`. | Review |
| 8 | Only the web app's routes pass `allow_unsafe=True`. The MCP server and Genie never do. | Tests |

The import-linter checks are set up in `pyproject.toml`. A test calls every route without a token, so making one public means adding it to that test's list.
