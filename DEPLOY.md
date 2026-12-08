# Deploying the Statute API

The backend is deployment-ready. It runs in Docker and needs two things:
a Postgres database and a `SECRET_KEY`. Render's free tier covers both
for a pilot (free web service + free Postgres, which expires after 90 days).

## Option A — Render (recommended for the pilot)

1. Push this folder to a GitHub repo, e.g. `Munachimso30/statute-api`.
2. Create a free account at https://render.com (sign in with GitHub).
3. Dashboard → **New +** → **Blueprint** → pick the `statute-api` repo.
   Render reads `render.yaml` and creates the web service + database.
4. Wait for the deploy to finish (a few minutes). The API is then live at
   `https://statute-api.onrender.com` and the docs at
   `https://statute-api.onrender.com/docs`.
5. Free web services spin down after inactivity, so the first request after
   a pause can take ~30–60 seconds. A paid plan ($7/month) keeps it awake.
6. Before the 90-day free-database expiry, upgrade the database to a paid
   plan in the Render dashboard or the data will be deleted.

## Option B — any Docker host (Fly.io, Railway, VPS)

Build and run the image:

```bash
docker build -t statute-api .
docker run -p 8000:8000 \
  -e SECRET_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(48))')" \
  -e DATABASE_URL="postgresql+psycopg2://user:password@host:5432/statute" \
  statute-api
```

Without `DATABASE_URL` it falls back to a local SQLite file, which is fine
for testing but will not survive a container restart on most hosts.

## After deploy

- Health check: `GET https://<your-host>/health` should return `{"status":"ok",...}`.
- Register a firm account, log in, and try `POST /api/calculate` from `/docs`.
- Rotate the `SECRET_KEY` if it is ever exposed; changing it logs everyone out.
