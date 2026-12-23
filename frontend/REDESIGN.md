# The web app's design

What the web app looks like and why, what must not change, and what Genie adds next. The decisions behind it are 18 to 20 in [DESIGN_DECISIONS.md](../DESIGN_DECISIONS.md).

## Layout

**Home → restaurant → menu → cart → checkout → tracking.**

| Screen | What it shows |
|---|---|
| Home, `/` | A link to an order in progress, dish pictures, the last delivered order, and restaurants nearby. Coupons are hidden for now, see decision 26 |
| Results, `/search` | Restaurants for one dish picture or a search, nearest first, each with its best match and price |
| Menu, `/restaurants/:id` | Dishes grouped by name, because menus list a dish in several sizes. Coming from "Dosa" lands on the dosas |
| Cart, checkout, tracking, orders, profile, welcome | The same behaviour as the first version, in the new look |

The header has the address, search, orders, profile and cart. Phones have tabs at the bottom, and a bar that leads to the cart.

Each restaurant has its own cart. The cart page lists the restaurants in a side panel, or a row on phones, and shows one cart at a time. A menu shows only its own restaurant's cart beside it.

**Left out because nothing is behind them:** favourites, rating an order, and help.

## Rules

- **Red means unsafe food or an error, and nothing else.** Always pair it with words. The artwork and logo are the only exceptions.
- Text on orange is brown. For orange text on a light background, use `text-ember`. The brighter orange is too hard to read.
- "Allergens not confirmed" never looks like "no allergens".
- Continuing as a guest stays the most prominent way in, because reviewers must get in without an account.
- Never offer a shortcut to an empty page. Dish pictures come from the API, and `BIRYANI20` is hidden where nobody sells biryani.
- "Order again" adds dishes through `useCartActions`, so it asks about unsafe food.
- Totals, fees and discounts are shown as the API sends them.
- Everything works with a keyboard, has visible focus and readable contrast, and respects reduced motion.

## Next: Genie

Genie is the AI assistant: a golden genie, opened from a small round button in the corner. The scripted demo of the idea is [demos/](demos/), version 3.

- A full-height panel on the right, where the cart is now, with two tabs: **Chat** and **Order**. The app stays usable beside it. On a phone it covers the screen.
- Restaurants appear as cards in the chat. Opening one shows its menu on the left.
- Genie knows what the user does in the app, and either suggests something or stays silent.
- A voice button allows ordering without touching the screen.
- Genie may place orders only as decision 20 allows.

**Before starting:** the MCP server must be built and tested. Genie then runs on a local model, see decision 21.
