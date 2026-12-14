# Mokoena Logistics

Website and customer portal for Mokoena Logistics, a courier and freight company in Gauteng.

> Mokoena Logistics is a fictional company. All names, numbers and addresses in this repo are made up.

- **Public site** (`web/`): static HTML with Bootstrap 5, served by Nginx.
- **App** (`app/`): Flask + Gunicorn. Parcel tracking API, contact form, and the customer portal.
- **Database**: MySQL 8.

```
web/       static site (Nginx serves it directly)
app/       Flask app → Docker image ghcr.io/geomancer-of-old/mokoena-app
db/        schema, seed script, database/user setup
deploy/    production files for mk-web01 (compose, Nginx, .env template)
compose.dev.yml   everything in containers, for local development
```

## Routes

| Path | Served by | What it does |
|---|---|---|
| `/`, `/*.html`, `/assets/*` | Nginx | Public site |
| `GET /api/track?code=MKL-123456` | App | Tracking status and scans, with no personal information |
| `POST /api/contact` | App | Saves the contact form (JSON) |
| `/login`, `POST /logout` | App | Customer portal sign-in |
| `/portal/` | App | Overview, shipments, invoices, bulk CSV booking (business accounts) |
| `/healthz` | App | Health check |

## Run it locally

Needs Docker with the Compose plugin.

```bash
docker compose -f compose.dev.yml up --build
```

Open http://localhost:8080. Demo logins, password `Mokoena-Demo-2026`:

- `lerato@dubecrafts.example`: business account (bulk booking)
- `sipho.khumalo@example.com`: personal account

Sample tracking numbers: `MKL-240117`, `MKL-240098`, `MKL-239954`.

Reset the database: `docker compose -f compose.dev.yml down -v`.

The dev stack loads a small fixed dataset (`db/dev-seed.sql`). For the full dataset, see [Seeding](#seeding).

## Deploy to mk-web01

Ubuntu Server 24.04 with MySQL 8, Nginx and Docker installed on the host.

```bash
# 1. Database and app user (set a real password in create-db.sql first)
sudo mysql < db/create-db.sql
sudo mysql mokoena < db/schema.sql

# 2. App
sudo mkdir -p /opt/mokoena
sudo cp deploy/docker-compose.yml /opt/mokoena/
sudo cp -r app /opt/mokoena/app
sudo cp deploy/.env.example /opt/mokoena/.env
sudo chmod 600 /opt/mokoena/.env
sudo nano /opt/mokoena/.env                   # SECRET_KEY, DB_PASSWORD
cd /opt/mokoena && sudo docker compose up -d

# 3. Static site and Nginx
sudo mkdir -p /var/www/mokoena
sudo cp -r web/. /var/www/mokoena/
sudo cp deploy/nginx/mokoena-proxy.conf /etc/nginx/snippets/
sudo cp deploy/nginx/mokoena.conf /etc/nginx/sites-available/mokoena
sudo ln -s /etc/nginx/sites-available/mokoena /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx

# 4. Data
# see Seeding below
```

The app container uses the host's network and binds to `127.0.0.1:8000`, so it reaches MySQL on localhost and only Nginx can reach it.

## Seeding

`db/seed.py` generates realistic data: 500 customers by default, about 2,500 shipments with tracking history, portal logins, and invoices for business accounts. Run it with a MySQL admin account (it needs `DELETE` for `--reset`, which the app user doesn't have).

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r db/requirements-seed.txt
export DB_NAME=mokoena DB_ADMIN_USER=root DB_ADMIN_PASSWORD='...'
python3 db/seed.py                    # 500 customers, seed 2026
python3 db/seed.py --reset --seed 7   # different data
```

The same `--seed` always produces the same data. Only the two demo accounts have known passwords.

## Releasing an image

Pushing a version tag builds the image and pushes it to GHCR:

```bash
git tag v1.0.0
git push origin v1.0.0
# -> ghcr.io/geomancer-of-old/mokoena-app:1.0.0
```

On the server, set `APP_VERSION` in `/opt/mokoena/.env`, then `docker compose pull && docker compose up -d`.

## Security notes

- All SQL uses parameterised queries. The shipments filter joins fixed SQL fragments, which Bandit flags as B608; it's a false positive and is skipped in CI.
- Passwords are hashed with bcrypt. Logins lock for 15 minutes after 5 failures, and Nginx rate-limits `/login` and `/api/`.
- Portal queries are always scoped to the signed-in customer; other customers' shipments return 404.
- HTML forms carry a CSRF token. The JSON API requires `Content-Type: application/json`.
- Public tracking returns no names, phone numbers or street addresses.
- The app container runs as a non-root user with a read-only filesystem and no Linux capabilities.
- Set `COOKIE_SECURE=true` once the site is on HTTPS.
