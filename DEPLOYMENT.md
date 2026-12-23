# Production setup

How the live Twiggy site is hosted, and how to update it. Last updated 2026-12-24.

**No passwords, keys or live addresses belong in this file.** It is in git. The addresses are left out so that bots don't find the site here and use up its free limits.

## Overview

```
People                              AI agents
        |  HTTPS                            |
Vercel: the website                         |
        |  forwards /api and /mcp           |  /mcp
Northflank: the backend's Docker image, port 8000
        |-- Neon: Postgres database
        |-- Sarvam: Genie's model
```

| Part | Where | Details |
|---|---|---|
| Backend | Northflank | Its own domain, set in Northflank |
| Docker image | Docker Hub, private | `lokesh824/twiggy-backend:latest`, for `linux/amd64` |
| Database | Neon | Branch `production`, database `twiggy`, Postgres 18, London (`eu-west-2`) |
| Genie's model | Sarvam | `sarvam-105b`, low thinking. At most 60 requests a minute for the whole site |
| Website | Vercel | Project `twiggy`, on its own domain |
| Genie's fallback model | Google AI Studio | `gemma-4-31b-it`, used when Sarvam fails. Much slower |

Useful addresses:

- Health check: `/api/health`. It doesn't touch the database, so it never wakes Neon.
- API docs: `/docs`
- MCP server for AI agents: `/mcp`

## Northflank settings

| Setting | Value |
|---|---|
| Image | `lokesh824/twiggy-backend:latest` |
| Registry login | Docker Hub username, and a read-only access token as the password |
| Port | 8000, HTTP, public |
| Start command | The image's own |
| Health check | HTTP, `/api/health`, port 8000 |

Environment variables:

| Name | Value |
|---|---|
| `PROD` | `true`, which selects Neon and Sarvam |
| `PORT` | `8000` |
| `PROD_DATABASE_URL` | Neon's address for the **`backend`** role |
| `SARVAM_API_KEY` | The Sarvam key |
| `GENIE_FALLBACK_URL`, `GENIE_FALLBACK_NAME`, `GENIE_FALLBACK_KEY` | The fallback model, as in `.env.example` |

Restart the service after changing one. If the database address or Sarvam key is missing, the backend stops at startup and the log names it.

## Vercel settings

| Setting | Value | Where |
|---|---|---|
| GitHub repo | `cosmosapien200/twiggy` | Vercel, under Git |
| Production branch | `prod` | Vercel |
| Root folder | `frontend` | Vercel |
| Install, build and output folder | `bun install --frozen-lockfile`, `bun run build`, `dist` | [`frontend/vercel.json`](frontend/vercel.json) |
| Which branches deploy | Only `prod` | `frontend/vercel.json` |

The website needs no keys.

- **`/api` and `/mcp` are forwarded to the backend.** The browser only talks to one site, so the backend needs no CORS setup, and AI agents can use the website's address too. If the backend's address changes, change it there and deploy again.
- **Other addresses open the app,** so links such as `/orders` work directly.
- Vercel ends a forwarded request after 120 seconds. The website reconnects by itself when that cuts off order tracking.

## Database roles

| Role | Used by | Can do |
|---|---|---|
| `backend` | The live site | Read, add, change and delete rows. It can't create, change, empty or drop tables |
| `twiggy_owner` | Migrations and seeding, from the project owner's computer | Everything |

`backend` was made with SQL. **Don't recreate it in Neon's console**, because roles made there get admin rights that can't be removed. Tables that `twiggy_owner` adds later are open to `backend` automatically.

## Where the secrets are

Only on the project owner's computer and in Northflank. Git and the Docker image leave out both files.

| File | Database address in it | Used for |
|---|---|---|
| `backend/.env` | `twiggy_owner` | Local work, with `PROD=false`, and migrations |
| `backend/.env.northflank` | `backend` | Pasting into Northflank |

## Deploy the backend

Run these from `backend/`.

1. Run the tests:

   ```bash
   uv run pytest
   ```

2. If there is a new migration, apply it to Neon before deploying. The code that is already live must still work with the changed tables.

   ```bash
   PROD=true uv run alembic upgrade head
   ```

3. Build and push the image:

   ```bash
   docker build --platform linux/amd64 --build-arg GIT_COMMIT="$(git rev-parse HEAD)" -t lokesh824/twiggy-backend:latest .
   docker push lokesh824/twiggy-backend:latest
   ```

4. Redeploy the service in Northflank, so that it pulls the new image.
5. Check it:

   ```bash
   curl https://BACKEND_ADDRESS/api/health
   ```

   This only shows that the server is up. The backend's root page shows the commit it runs. Log in and search too, to check the database.

## Deploy the website

Vercel deploys the website whenever the **`prod`** branch on GitHub changes. Pushing or merging to `main` or any other branch deploys nothing.

1. Merge the work into `main`, with its tests passing.
2. If the API changed, deploy the backend first.
3. Move `prod` up to `main`:

   ```bash
   git fetch origin
   git push origin origin/main:prod
   ```

Never commit straight to `prod`, or step 3 will be refused. To undo a bad deploy, use "Instant Rollback" in Vercel.

`prod` doesn't deploy the backend, which has its own steps above.

## Set up a new database

Create it as `twiggy_owner`, put its address in `backend/.env`, then create the tables and load the 120 restaurants and 3,000 dishes:

```bash
PROD=true uv run alembic upgrade head
PROD=true uv run python -m seed.load
```

Then make the `backend` role in Neon's SQL editor, with a long random password:

```sql
CREATE ROLE backend LOGIN NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD '...';
REVOKE TEMPORARY, CREATE ON DATABASE twiggy FROM PUBLIC;
GRANT CONNECT ON DATABASE twiggy TO backend;
GRANT USAGE ON SCHEMA public TO backend;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO backend;
REVOKE INSERT, UPDATE, DELETE ON alembic_version FROM backend;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO backend;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO backend;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE ON SEQUENCES TO backend;
```

## Be careful

- **`PROD=true` on your own computer changes the live database.** Put it in front of a single command, as above, instead of in `.env`.
- **`seed.load --replace` deletes every cart and order.** Never run it on the live database once people are using it.
- **Neon's free plan has 100 compute-hours a month,** and the database is suspended if they run out. Nothing should query it around the clock.
