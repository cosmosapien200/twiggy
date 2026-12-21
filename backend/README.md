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

There is no API to run yet, only the database schema.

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
