# Twiggy backend

The commerce API for Twiggy: accounts, profiles, restaurants, carts and orders.

## Tech stack

| Area | Choice | Used for |
|---|---|---|
| Language | Python 3.12 | All backend code |
| Framework | FastAPI | HTTP API and generated API docs |
| Validation | Pydantic | Request and response schemas |
| Database | Postgres 17 | Neon when deployed, Docker locally |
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
scripts/db.sh start           # start Postgres and create both databases
uv run alembic upgrade head   # create the tables
```

Then start the API:

```bash
uv run uvicorn app.main:api --reload
```

Interactive API docs are at http://localhost:8000/docs.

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

Send the token as `Authorization: Bearer <token>`. Tokens last 30 days. Budgets are in whole rupees.

### Get a test token

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

It returns `{"token": "..."}`. `diet` is `veg`, `jain`, `eggetarian` or `nonveg`. Common names such as "peanuts", "milk" or "Bangalore" are understood. Unknown allergens and cities are rejected, never ignored.

## Everyday commands

| Task | Command |
|---|---|
| Run the tests | `uv run pytest` |
| Lint and format | `uv run ruff check . && uv run ruff format .` |
| Check the structure rules | `uv run lint-imports` |
| Create a migration after changing models | `uv run alembic revision --autogenerate -m "what changed"` |
| Apply migrations | `uv run alembic upgrade head` |
| Stop Postgres (data is kept) | `scripts/db.sh stop` |

Read every generated migration before applying it. Alembic doesn't notice changes to CHECK constraints, so add those by hand.

**DBeaver connection:** host `localhost`, port `5432`, database `twiggy`, user `twiggy`, password `twiggy`. Tests wipe the separate `twiggy_test` database on every run.

## More

- [ARCHITECTURE.md](ARCHITECTURE.md): folder layout and code rules
- [DESIGN_DECISIONS.md](../DESIGN_DECISIONS.md): why we made the major choices
