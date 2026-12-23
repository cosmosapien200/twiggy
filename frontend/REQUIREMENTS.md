# Frontend requirements

Read this before building any screen that shows food, the cart or the bill. Tick an item only once it is built and tested.

## Must have: unsafe food

"Unsafe" means the API returned an `unsafe_reason`: the dish has, or may have, one of the user's allergens, or it doesn't fit their diet. People may still order it, for a friend for example, but never by accident. See decision 12 in [DESIGN_DECISIONS.md](../DESIGN_DECISIONS.md).

- [x] **Red "Unsafe" tag** on every unsafe dish, wherever food is shown: search results, menus, the cart, the order preview and past orders. Show the reason beside it. Don't rely on colour alone: the word must be there too.
- [x] **Confirmation popup before an unsafe dish is added to the cart.** For example: "This isn't safe for you. It contains peanut. Add it anyway?" The buttons are "Cancel", which is the default, and "Add anyway".
- [x] **Warning again before placing the order.** If the preview has any item with a `warning`, list those dishes and warnings in red beside the "Place order" button.
- [x] **"Show dishes that aren't safe for me" switch** in search, off by default.
- [x] **Diet picker** (All, Eggetarian, Veg, Jain) on menus and the restaurant list. It starts from the profile. Choosing a looser diet shows those dishes with the Unsafe tag, and never dishes with the user's allergens in search.
- [x] **Ask again if the warning changes**, such as after the user adds an allergy. Cart items that need this have `needs_confirmation: true`.

### How it works with the API

| Step | Call |
|---|---|
| Show unsafe dishes in search | `GET /api/restaurants?include_unsafe=true` |
| Add a dish | `POST /api/carts/items` with `dish_id` and `quantity` |
| If it is unsafe | The API returns 422 with `detail`, `dish_id` and `warning`. Show the popup with `warning` |
| The user accepts | Send the same request again with `accept_warning` set to exactly the warning shown |
| Confirm again for a dish already in the cart | `PUT /api/carts/items/{dish_id}` with its `quantity` and `accept_warning` |

- Always show the popup before sending `accept_warning`. Never send it automatically.
- The preview is refused with the same 422 if any dish still needs confirming.
- Genie and the MCP server can never order unsafe dishes. If Genie refuses one, the chat can link to the dish's menu, where the user can add it themselves.
