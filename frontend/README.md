# Twiggy web app

React, Vite, TypeScript, Tailwind, shadcn/ui and TanStack Query, with Bun for packages.

**This is not the final UI.** It is a working skeleton, built to verify the functionality against the backend. The theme and feel of the site will be revamped later. The behaviour in [REQUIREMENTS.md](REQUIREMENTS.md) must survive that.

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
| `src/features/` | Pieces shared by several screens: dish rows, cart, profile fields |
| `src/pages/` | One file per screen |
| `src/components/ui/` | shadcn/ui components |
| `src/test/` | Tests that run the real app against a scripted API |

## Rules

- Change the cart only through `useCartActions`. It is the one place that shows the popup and sends `accept_warning`.
- Red means unsafe food or an error. Don't use it for anything else.
- Only the tracking screen polls.
- Genie's chat panel can share the right-hand column with the cart (`CartAside`).

TypeScript stays on version 5 for now, because `openapi-typescript` doesn't work with 7.
