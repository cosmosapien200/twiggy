# Twiggy web app

React, Vite, TypeScript, Tailwind, shadcn/ui and TanStack Query, with Bun for packages.

People pick a restaurant, or a kind of dish and then a restaurant, and order from its menu. [REDESIGN.md](REDESIGN.md) describes the look and layout. The behaviour in [REQUIREMENTS.md](REQUIREMENTS.md) is required.

## Run it

Start the backend first, following [backend/README.md](../backend/README.md). Then, from `frontend/`:

```bash
bun install
bun run dev
```

Open http://localhost:5173. Calls to `/api` go to `http://localhost:8000`. To use another backend, set `TWIGGY_API`:

```bash
TWIGGY_API=http://localhost:8010 bun run dev
```

| Task | Command |
|---|---|
| Run the tests | `bun run test` |
| Check types | `bun run typecheck` |
| Lint | `bun run lint` |
| Production build | `bun run build` |
| Regenerate the API types, with the backend running | `bun run types` |

When deployed, the host must send `/api` to the backend, and every other unknown path to `index.html`.

## Where things are

| Path | What it holds |
|---|---|
| `src/api/` | The API client, generated types and queries |
| `src/features/cart-actions.tsx` | Every cart change, including the unsafe food popup |
| `src/features/genie/` | The chat panel, its cards, and the state of the chat |
| `src/features/` | Pieces shared by several screens: restaurant cards, dish cards, filters, cart, profile fields |
| `src/pages/` | One file per screen |
| `src/assets/dishes/` | Pictures of dishes, see below |
| `src/components/ui/` | shadcn/ui components |
| `src/test/` | Tests that run the real app against a scripted API |

## Dish pictures

Put images in `src/assets/dishes/`, named after the dish: `masala-dosa.webp` is used for every Masala Dosa, whatever its size. A shorter name such as `dosa.webp` covers every dosa without its own picture. Dishes with no image get a drawing, so images can be added a few at a time. More photos of the same dish are `masala-dosa-2.webp`, `masala-dosa-3.webp` and so on. Each dish on a menu picks one by its id, and always the same one. Square images with the food in the centre work best, because the home page crops them to a circle.

The photos so far come from Wikimedia Commons and Openverse, under licences that allow this use but mostly require credit. **When you add or replace a photo, update `credits.json` in the same folder.** The `/credits` page shows it, and a test checks that every photo has an entry. Only use photos you took, or ones whose licence allows it.

## Rules

- Change the cart only through `useCartActions`. It is the one place that shows the popup and sends `accept_warning`.
- Red means unsafe food or an error. Don't use it for anything else.
- Nothing polls. `useOrder` follows an order through the server's stream.
- Inside a page, use `roomy:` instead of `lg:`. It also counts the space Genie's panel takes.
- There is one cart for each restaurant. `useCarts` returns them all, and `cartAt` picks one.

TypeScript stays on version 5 for now, because `openapi-typescript` doesn't work with 7.
