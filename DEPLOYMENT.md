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
| Genie's fallback model | Google AI Studio | `gemini-3.5-flash-lite`, used when Sarvam fails. The free tier allows 15 requests a minute and 500 a day |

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
| `SARVAM_API_KEY` | The Sarvam key, for Genie's model and voice |
| `GENIE_FALLBACK_URL`, `GENIE_FALLBACK_NAME`, `GENIE_FALLBACK_KEY`, `GENIE_FALLBACK_EFFORT` | The fallback model, as in `.env.example` |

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

## Deploy a new version

Everything goes live from the **`prod`** branch. Pushing or merging to `main` or any other branch deploys nothing.

1. Merge the work into `main`, with its tests passing.
2. If there is a new migration, apply it to Neon first, from `backend/`. The code that is already live must still work with the changed tables.

   ```bash
   PROD=true uv run alembic upgrade head
   ```

3. Move `prod` up to `main`:

   ```bash
   git fetch origin
   git push origin origin/main:prod
   ```

   This starts two things on their own:
   - **Vercel** deploys the website.
   - **GitHub Actions** tests the backend, builds its image and pushes it to Docker Hub, as `latest` and as the commit's short hash. If a check fails, nothing is pushed. See [`backend-image.yml`](.github/workflows/backend-image.yml).

4. When the workflow is done, redeploy the service in Northflank. It doesn't notice new images by itself.
5. Open the backend's root page. It shows the commit it runs.

**Rules**

- **Never push an image to Docker Hub by hand.** Images only come from `prod`, so each one matches a commit that passed its tests.
- **Never commit straight to `prod`,** or step 3 will be refused.
- **If the API changed,** the website may be live a few minutes before the backend. Keep the old website and the new API working together, and the other way round.

**To undo a bad version,** use "Instant Rollback" in Vercel. In Northflank, change the image's tag from `latest` to the hash of an earlier commit.

The workflow needs one secret in the GitHub repo: `DOCKERHUB_TOKEN`, a Docker Hub access token that can read and write.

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
