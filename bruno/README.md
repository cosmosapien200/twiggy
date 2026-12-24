# Twiggy API - Bruno collection

Manual-testing collection for the Twiggy backend. Every endpoint under `backend/app/`
has a request here, grouped by feature.

## Before you start

1. Start the backend from `backend/`:

   ```bash
   uv run uvicorn app.main:api --reload
   ```

   It listens on `http://localhost:8000`.
2. Make sure the database is set up and seeded (see `backend/README.md`), so there are
   restaurants and dishes to search.

## Open in Bruno

1. Open Bruno and choose **Open Collection**.
2. Select this `bruno/` folder.
3. Pick the **local** environment from the environment dropdown (top-right).

## Getting a token

Private endpoints need `Authorization: Bearer <token>`. Run any one of these; each saves
the returned token into the `token` variable automatically:

- **Auth > Eval token** (fastest - creates a throwaway test user)
- **Auth > Sign up**
- **Auth > Login**
- **Auth > Create guest user**

Once one of them has run, `token` is set and every private request works.

## Suggested testing order

1. **Health check** - confirm the server is up.
2. **Auth > Eval token** - get a token.
3. **Auth > Current user** - confirm the token works.
4. **Profile** - get, then replace.
5. **Search > Search restaurants** - saves `restaurantId` and `dishId`.
6. **Search > Get menu** - uses `restaurantId`.
7. **Cart > Add item** - uses `dishId`. Each restaurant has its own cart.
8. **Cart** - get, change quantity, remove item, clear.
9. **Cart > Add item** again - an empty cart can't be previewed.
10. **Orders > Preview order** - saves `confirmationId`.
11. **Orders > Place order** - uses `confirmationId`, saves `orderId`.
12. **Orders** - list, track, cancel.
13. **Auth > Logout** - do this last, because the token stops working.

Run the requests one at a time in this order. Bruno's "Run collection" follows the folder order
instead, so it logs out before reaching the private requests.

## Variables

| Variable         | Where it comes from                | Used by                       |
| ---------------- | ---------------------------------- | ----------------------------- |
| `baseUrl`        | environment (`http://localhost:8000`) | every request             |
| `token`          | set by signup/login/guest/eval     | all private requests          |
| `restaurantId`   | captured from search               | get menu, clear cart          |
| `dishId`         | captured from search               | cart add/change/remove        |
| `confirmationId` | captured from order preview        | place order                   |
| `orderId`        | captured from place/list orders    | track/cancel                  |

> `token` is marked as secret in the `local` environment, so Bruno doesn't write its value to
> `environments/local.bru`. Keep it marked as secret, because that file is in git.

## Notes

- All money is in rupees.
- Cart item quantity must be 1-1000.
- Order status advances on its own: `PLACED` -> `ACCEPTED` -> `PREPARING` ->
  `OUT_FOR_DELIVERY` -> `DELIVERED`. An order can be cancelled until it is out for delivery.
- Optional search filters are prefixed with `~` (disabled). Remove the `~` to enable one.
- Requests that use a captured id (`restaurantId`, `dishId`, ...) expect the request that
  captures it to have run first; otherwise the id is empty and the request fails.