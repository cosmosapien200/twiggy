# Twiggy backend

The commerce API for Twiggy: accounts, profiles, restaurants, carts and orders, plus Genie, its chat agent.

## Tech stack

| Area | Choice | Used for |
|---|---|---|
| Language | Python 3.12 | All backend code |
| Framework | FastAPI | HTTP API and generated API docs |
| Validation | Pydantic | Request and response schemas |
| Database | Postgres 17 | Neon when deployed, Docker locally |
| AI agent tools | Official MCP Python SDK | The MCP server at `/mcp` |
| Chat agent | Pydantic AI | Genie |
| Database access | SQLAlchemy (async) with psycopg 3 | Tables and queries |
| Password hashing | Argon2, through pwdlib | Storing passwords safely |
| Migrations | Alembic | Database schema changes |
| Database viewer | DBeaver | Browsing tables and drawing diagrams (change tables through Alembic, not here) |
| Packages | uv | Dependencies and virtual environment |
| Tests | pytest | Unit and API tests |
| Linting and formatting | Ruff | Code style and common mistakes |
| Structure checks | import-linter | Enforcing the import rules between features |

## Setup

You need [uv](https://docs.astral.sh/uv/) and Docker. Run these from `backend/`:

```bash
uv sync                       # create .venv and install dependencies
cp .env.example .env          # local settings
scripts/db.sh setup           # start Postgres, create the tables and load the dataset
```

Then start the API:

```bash
uv run uvicorn app.main:api --reload
```

Interactive API docs are at http://localhost:8000/docs. To call every endpoint from [Bruno](https://www.usebruno.com/), open the [`bruno/`](../bruno/README.md) collection.

## Data

The contest's dataset is in [`data/twiggy_genie_v1/`](../data/twiggy_genie_v1/README.md): 120 restaurants, 3,000 dishes and 40 sample requests. The setup loads it.

- **Ids are kept as they are** (`R001`, `D0001`), because the contest's tests use them. They are our primary keys.
- **Nothing is dropped.** The import stops on any field or value it doesn't recognise.
- **To load it again**, run `uv run python -m seed.load --replace`. This also **deletes all carts and orders**.
- **If restaurant descriptions change**, run `uv run seed/scan_descriptions.py`. Agents only see the ones it finds clean. It downloads about 1 GB the first time.
- **Delivery fees and offers** aren't in the dataset. Ours are at the top of `seed/load.py`. Delivery is free.
- **For a new Neon database**, see [Local or live](#local-or-live).

### Local or live

`PROD` in `.env` picks the database and Genie's model together:

| | `PROD=false` (the default) | `PROD=true` |
|---|---|---|
| Database | `DATABASE_URL`, Postgres in Docker | `PROD_DATABASE_URL`, Neon |
| Genie's model | `GENIE_MODEL_*`, a local one | Sarvam 105B, with `SARVAM_API_KEY` |

With `PROD=true`, the app won't start if either of those two is missing. Restart it after changing `.env`.

To set up a new Neon database, put its URL in `PROD_DATABASE_URL`, set `PROD=true`, and run:

```bash
uv run alembic upgrade head      # create the tables
uv run python -m seed.load       # load the dataset
```

Run those two as the database's owner. The live site should use the `backend` role instead, which can change rows but not tables ([decision 34](../DESIGN_DECISIONS.md)). So `PROD_DATABASE_URL` is the owner's address on your computer, and `backend`'s on the hosting service.

**`PROD=true` applies to every command except the tests**, which always use `TEST_DATABASE_URL`. So migrations, `seed.load --replace` and the evals would change the live database. Set it back to `false` when you're done.

### Stand-in data

There is also stand-in data in the same format, which the tests use. To load it instead:

```bash
uv run python -m seed.generate                 # writes data/synthetic/
uv run python -m seed.load ../data/synthetic --replace
```

It is always the same, and has traps the real files don't, such as dishes with unknown allergens.

## API

| Method and path | Login | What it does |
|---|---|---|
| `POST /api/auth/signup` | No | Create an account and profile, and return a token |
| `POST /api/auth/login` | No | Return a new token |
| `POST /api/auth/guest` | No | Create a throwaway user for the demo |
| `POST /api/eval/token` | No | Create a fresh user for automated tests |
| `GET /api/health` | No | Check that the server is up |
| `GET /api/auth/me` | Yes | Show the current user |
| `POST /api/auth/logout` | Yes | Revoke the token used for this request |
| `GET /api/profile` | Yes | Show the profile |
| `PUT /api/profile` | Yes | Replace the whole profile |
| `GET /api/restaurants` | Yes | Search for dishes the user can safely order, or all dishes with `include_unsafe` |
| `GET /api/restaurants/dish-types` | Yes | List the kinds of dish the user can order now, such as Dosa |
| `GET /api/restaurants/{id}/menu` | Yes | Show a full menu, marking unsafe dishes |
| `GET /api/carts` | Yes | Show the user's carts, one for each restaurant |
| `DELETE /api/carts/{restaurant_id}` | Yes | Empty one cart |
| `POST /api/carts/items` | Yes | Add a dish |
| `PUT /api/carts/items/{dish_id}` | Yes | Change a quantity |
| `DELETE /api/carts/items/{dish_id}` | Yes | Remove a dish |
| `POST /api/orders/preview` | Yes | Show one cart's final bill and return a confirmation id |
| `POST /api/orders` | Yes | Place the order, using that confirmation id |
| `GET /api/orders` | Yes | List recent orders |
| `GET /api/orders/{id}` | Yes | Track an order |
| `POST /api/orders/{id}/cancel` | Yes | Cancel an order that hasn't left yet |
| `GET /api/orders/{id}/events` | Yes | Stream the order's status as it changes |
| `GET /api/genie/chat` | Yes | Show the current chat with Genie |
| `POST /api/genie/chats` | Yes | Start a new chat |
| `POST /api/genie/chats/{id}/messages` | Yes | Send a message and stream the reply |
| `POST /api/genie/chats/{id}/orders` | Yes | Place an order with a bill's button |
| `DELETE /api/genie/chats/{id}/rules` | Yes | Remove an allergy or diet said in the chat |

Send the token as `Authorization: Bearer <token>`. Tokens last 30 days, or 60 for test users. All money in the API is in rupees.

### Genie

Genie needs a model with an OpenAI-compatible API. Set `GENIE_MODEL_URL` and `GENIE_MODEL_NAME` in `.env`, and `GENIE_MODEL_KEY` if it needs a key. With `PROD=true`, it uses Sarvam instead. Everything else works without one. The tests use a fake model.

### Tools for AI agents

The same app serves an MCP server at `/mcp`, using the same tokens. The [main README](../README.md) shows how to connect a client.

To check that a real model uses the tools sensibly, run the [evals](evals/README.md).

### Get a test token

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

It returns `{"token": "..."}`. `diet` is `veg`, `jain`, `eggetarian` or `nonveg`. Common names such as "peanuts", "milk" or "Bangalore" are understood. Unknown allergens and cities are rejected, never ignored.

## Docker image

The image holds the API and its migrations. The root page shows the commit it was built from. It has no settings, passwords or dataset in it. From `backend/`:

```bash
docker build --build-arg GIT_COMMIT="$(git rev-parse HEAD)" -t twiggy-backend .
docker run --rm --network host --env-file .env twiggy-backend   # http://localhost:8000
```

`--network host` lets the container reach the local Postgres and model. On a hosting service, set `PROD=true`, `PROD_DATABASE_URL` and `SARVAM_API_KEY` as environment variables instead. The API listens on `PORT`, or 8000 if it isn't set.

For the live setup and how to update it, see [DEPLOYMENT.md](../DEPLOYMENT.md).

The image doesn't change the database when it starts. Set up Neon first, from a checkout: see [Local or live](#local-or-live).

## Everyday commands

| Task | Command |
|---|---|
| Run the tests | `uv run pytest` |
| Lint and format | `uv run ruff check . && uv run ruff format .` |
| Check the structure rules | `uv run lint-imports` |
| Create a migration after changing models | `uv run alembic revision --autogenerate -m "what changed"` |
| Apply migrations | `uv run alembic upgrade head` |
| Start Postgres again | `scripts/db.sh start` |
| Stop Postgres (data is kept) | `scripts/db.sh stop` |

Read every generated migration before applying it. Alembic doesn't notice changes to CHECK constraints, so add those by hand.

**DBeaver connection:** host `localhost`, port `5432`, database `twiggy`, user `twiggy`, password `twiggy`. Tests wipe the separate `twiggy_test` database on every run.

## More

- [ARCHITECTURE.md](ARCHITECTURE.md): folder layout and code rules
- [DESIGN_DECISIONS.md](../DESIGN_DECISIONS.md): why we made the major choices
