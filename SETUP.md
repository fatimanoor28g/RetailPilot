# RetailPilot setup guide (for a new store)

This guide sets up RetailPilot for one Shopify store. Each store gets its own copy of the code, its own database and its own secrets.

## 1. What you need

- A GitHub account (keep the repository private)
- A Neon account (free, no card)
- A Gmail account with a 2-Step Verification app password
- A Google Gemini API key (for listing suggestions)
- Optional: Vercel (API page) and Streamlit Community Cloud (dashboard)

## 2. Create the Shopify app

1. In the Shopify Dev Dashboard (dev.shopify.com), create an app with **Custom distribution** for the store.
2. Set these access scopes: `read_products`, `read_orders`, `read_returns`. Do not add write scopes.
3. Under protected customer data, enable **Level 1** only, for orders. Do not select name, email, phone or address fields.
4. Install the app on the store and copy the **Client ID** and **Client secret**.

## 3. Create the database

1. In Neon, create a project and copy the connection string.
2. Make sure it starts with `postgresql+psycopg://` and ends with `?sslmode=require`.

## 4. Copy the code

1. Copy the RetailPilot repository to a new private GitHub repository.
2. Add these repository secrets (Settings > Secrets and variables > Actions):
   - `DATABASE_URL`: the Neon string from step 3
   - `SHOPIFY_SHOP`: only the store subdomain, for example `mystore` (not the full domain)
   - `SHOPIFY_CLIENT_ID` and `SHOPIFY_CLIENT_SECRET`: from step 2
   - `SMTP_USER`, `SMTP_PASSWORD` and `ALERT_TO`: Gmail details
   - `GEMINI_API_KEY`: optional

## 5. Set up the tables

1. Run the **Daily price check** workflow once. It creates the tables.
2. Then, on your own PC with `DATABASE_URL` set, run `alembic stamp head`. This marks the migration history as current.

## 6. Add competitors

Edit `competitors.txt`, one store per line, for example `https://competitor-store.com`. Confirm each one opens `/products.json` in a browser before adding it. Then run the **Competitor price check** workflow once.

## 7. Dashboard

1. Deploy `dashboard.py` on Streamlit Community Cloud.
2. In the app secrets, add `DATABASE_URL` in TOML format, on one line.
3. Open `dashboard.py` and check the constant `OWN_STORE_NAME`. It must match the own store name used by this copy. Change it if the store name is different.
4. Set the app to private (Settings > Sharing) with the owner's email.

## 8. Check that it works

- Daily price check: green, with the own store line in the logs.
- Competitor price check: one line per competitor.
- Dashboard: loads, and shows the own store data after the first run.

## Common problems

- **Invalid format for DATABASE_URL:** the value has quotes, spaces or a prefix. Paste only the bare connection string.
- **Missing or invalid client secret:** the secret was copied with extra characters. Copy it again.
- **Access denied for returns:** a write scope is missing or was not accepted. Only read scopes are needed.
- **429 Too Many Requests on a competitor:** wait, then run again. The code already retries.
