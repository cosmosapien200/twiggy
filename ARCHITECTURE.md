# Architecture

Twiggy lets people order food by hand, by chatting with Genie, or from any AI assistant that speaks MCP. All three end in the same Python services, so every rule applies to all of them.

- [backend/ARCHITECTURE.md](backend/ARCHITECTURE.md) has the backend in detail: folders, code rules, and each part step by step.
- [DESIGN_DECISIONS.md](DESIGN_DECISIONS.md) has each major choice, with its reasons and trade-offs.

## The parts

```mermaid
flowchart TD
    Assistants["AI assistants<br/>Claude Desktop, Cursor, MCP Inspector"]
    Web["Web app<br/>React"]
    subgraph Backend["Backend, one FastAPI app"]
        Genie["Genie<br/>chat agent, /api/genie"]
        MCP["MCP server<br/>/mcp, 11 tools"]
        REST["REST API<br/>/api"]
        Services["Services<br/>search, carts, orders, safety rules"]
    end
    Model["Language model<br/>any OpenAI-compatible API"]
    DB[("Postgres")]
    Assistants -->|"bearer token"| MCP
    Web -->|"browse and order by hand"| REST
    Web -->|"chat, streamed back"| Genie
    Genie --> Model
    Genie -->|"the user's own token"| MCP
    MCP --> Services
    REST --> Services
    Services --> DB
```

| Part | Where | What it does |
|---|---|---|
| Web app | `frontend/` | Browsing, carts, checkout, live tracking, and Genie's chat panel |
| REST API | `backend/app/*/routes.py` | What the web app calls, plus `POST /api/eval/token` |
| MCP server | `backend/app/mcp/` | The contest's 8 tools, and 3 more. A thin layer that finds the user and calls a service |
| Genie | `backend/app/genie/` | Our agent. It shops through the MCP server, like any other assistant |
| Services | `backend/app/*/service.py` | Every business rule |
| Evals | `backend/evals/` | Conversations between a scripted user and a real model |

## From a request to an order

1. **Search:** the user's city, diet and allergens come from their profile, so no agent can leave them out. ETA is the dish's prep time plus travel time: the straight-line distance plus 30%, at 20 km/h.
2. **Cart:** each restaurant has its own cart. Adding a dish checks diet, allergens and distance.
3. **Preview:** the same checks run again. The items, prices, address and total are saved, and the saved row's id is the **confirmation id**.
4. **Place:** the id must belong to the user, be less than 10 minutes old, be unused, and match the cart as it is now. The checks run a third time.
5. **Track:** the time of every stage is saved with the order, and the status is worked out from the clock: `PLACED`, `ACCEPTED`, `PREPARING`, `OUT_FOR_DELIVERY`, `DELIVERED`. A delivery takes 3 minutes. Changes are pushed to the web app.

## Rules that live in code

A model can forget an instruction, or be tricked by text in a menu. So these don't depend on one:

| Rule | How it is enforced |
|---|---|
| Never an unsafe dish | One function, `why_unsafe`, decides for search, menus, carts and orders. If a dish's allergens aren't confirmed, it is unsafe for anyone with an allergy |
| No order without a preview | The database only accepts an order linked to one, by the same user, and only once |
| Ask again above ₹2,000 | The first attempt is always refused and recorded. A client that can show a popup asks the user directly |
| Nothing above the budget | An agent's order over the user's budget is refused until the budget itself is changed |
| Closed restaurants | Preview and order are refused |
| Injected instructions | Agents only get a restaurant's description if a scanner passed that exact text. If one slips through, the rules above still hold, and the address always comes from the profile |

In the web app, a person can still choose an unsafe dish after reading a warning, because people order for friends. Agents can't.

**When Genie asks and when it acts:** it searches at once if there is anything to search by, and asks one question if not. It fills the cart without asking, because that can be undone. It never orders without a yes, given in a later message than the bill. The model decides what the user means, and code decides what may happen because of it.

## Data model

```mermaid
erDiagram
    users ||--o{ auth_tokens : "logs in with"
    users ||--|| profiles : has
    profiles ||--o{ profile_allergens : avoids
    cities ||--o{ profiles : "is in"
    restaurants ||--o{ dishes : sells
    dishes ||--o{ dish_allergens : contains
    users ||--o{ carts : owns
    restaurants ||--o{ carts : "one per user"
    carts ||--o{ cart_items : holds
    carts ||--o{ order_previews : "is billed as"
    order_previews ||--o{ order_preview_items : lists
    order_previews ||--o| orders : "becomes"
    users ||--o{ orders : places
    users ||--o{ chats : has
    chats ||--o{ chat_messages : holds
    chat_messages ||--o{ chat_bills : showed
```

- Each fact is stored once. Totals, order status and an order's items are worked out from other rows.
- A preview copies names and prices on purpose, because it records what the user agreed to.
- Money is stored in paise, as whole numbers. Tokens are stored only as hashes, and passwords with Argon2.

## Main trade-offs

| Choice | What we gain | What it costs |
|---|---|---|
| MCP server inside the backend | One set of rules, and one thing to deploy | Both restart together |
| No MCP sessions | Restarts don't disconnect anyone | Everything between two calls lives in the database |
| Agents only see scanned descriptions | They can use the clean ones, and the 8 injected ones stay out | A cleverly worded attack could pass the scanner. New text stays hidden until it is scanned |
| Status worked out from the clock | No background job, so a free database can sleep | A stage can't be delayed halfway |
| Our own bearer tokens, not OAuth | One simple login for every client | Clients that only support OAuth need a bridge |
| Only `is_open` closes a restaurant | Tests don't depend on the time of day | One can be open outside the hours it shows |
| A reply lives in one server's memory | Simple streaming | A restart ends a reply, though nothing it did is lost |
