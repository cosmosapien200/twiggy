# The web app's design

What the web app looks like and why, and what must not change. The decisions behind it are 18 to 20 in [DESIGN_DECISIONS.md](../DESIGN_DECISIONS.md).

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

## Diet picker

Menus and the restaurant list have one picker: All, Eggetarian, Veg and Jain (`DietPicker`). It starts from the profile's diet, only changes what is shown, and is passed on from the list to the menu. Dishes outside the profile keep the red Unsafe tag and the popup.

## Genie

Genie is the AI assistant: a golden genie, opened from a round button in the corner. The scripted demo of the idea is in [demos/](demos/), version 3.

- **Wide screens:** a panel on the right with two tabs, **Chat** and **Your carts**. The page stays usable beside it, and a menu's own cart column makes way for it.
- **Phones:** the panel covers the screen. Opening a menu or order from the chat closes it.
- **Artwork:** `genie-happy` welcomes, `genie-suggests` invites, and `genie-tied` appears when an order above ₹2,000 needs a second yes. `genie-listens` listens during a spoken conversation, and `genie-approves` gives a thumbs up on the card of a new order. Above ₹2,000 that is `genie-cheers`, with all six arms. Two are animated: `genie-blinks` is the round button, and `genie-thinks` shows while Genie works. `MovingGenie` shows a still picture to people who ask for less motion. The puppy is Twiggy, who delivers. Never use the puppy as Genie.
- **While Genie works:** each step appears in plain words, such as "Found 10 dishes", with the thinking genie below until the answer starts.
- **Genie's words** may use Markdown (`markdown.tsx`): bold, lists, small headings and tables. Links and pictures are left out, because a restaurant's text could trick the model into writing one. The user's own messages stay plain.
- **Dish cards** have the app's own "Add" button and stepper (`DishControl`), and keep working later in the chat. Adding sends no message: Genie gets the current carts with the next one. If the user can't have a dish any more, its card says "Not safe for you" instead.
- **A bill** that no longer matches the cart offers a new bill instead of "Place order".
- **Cards:** dishes, bills, rules and orders come from the API's events, never from Genie's text. Only the newest bill for a restaurant has a "Place order" button.
- **Home:** an "Ask Genie" box, with examples that suit the time of day.
- **Page layouts:** use the `roomy:` variant instead of `lg:` inside a page. It measures the page itself, so it also counts the panel.

- **Voice:** the send button is a microphone while the box is empty. One tap starts a conversation: Genie appears in place of the box, with whose turn it is ("Listening…", "Genie is thinking…", "Talk to interrupt Genie") and an "End" button, until the user ends it or is silent for 30 seconds. The phone's screen stays on meanwhile. Genie answers aloud, and "Stop speaking" shows meanwhile. If the browser can't run the models, it is tap to talk: "Listening…", the seconds, and buttons to cancel and send. Browsers without a microphone never see the button.
  - **Genie shows what is happening** (`voice-stage.tsx`): he listens, thinks, speaks or approves, and one picture fades into the next. Only one Genie is shown at a time, so the chat leaves out its own while he is here.
  - **The smoke from his lamp** (`smoke.ts`) swells with whoever is speaking, with little stars when it is loud. Keep it warm and hand-made, like his pictures: no glowing orbs or bars.
  - **Less motion:** for people who ask for it, the smoke still changes size, because that shows they are heard, and pictures still fade. Nothing drifts, floats or leans.
  - **On a phone on its side** (`short:`), Genie and the buttons are next to each other, so the chat keeps some room.
  - `fillers.ts` picks what Genie says while the user waits, and `use-speaker.ts` plays it: one at most for each spoken message, and never over his reply.
  - `turn.worker.ts` runs the models, `turn-finder.ts` decides when a turn starts and ends, `mel.ts` prepares the sound for Smart Turn, and `use-conversation.ts` connects them to the microphone. The models and their licences are in `src/assets/voice`.

Still to come: what Genie remembers.
