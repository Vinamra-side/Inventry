# Saiko • Independent franchise edition

This branch is a standalone replacement for the hosted app. One Flask process serves a responsive web interface, local username/password authentication, inventory, production, invoicing and reports. SQLite holds records and photos. No external database, billing API, licence service, payment gateway, CDN or third-party login is required. Package installation needs Python packages from PyPI or a local wheel directory. After setup, normal operation requires no internet connection. Staff at different sites must connect to the **same server** to see shared records.

## Vercel or another read-only Python host

For local-only use skip this section. A hosted function cannot safely persist the local SQLite database. The hosted edition uses standard PostgreSQL, including for photos. No billing or licensing API is involved. Use a separate database for previews, and keep credentials out of the repository.

1. On a trusted workstation check out this branch and install the requirements below. Set **SAIKO_DATABASE_URL** in your shell to a PostgreSQL connection string for the intended environment, with TLS enabled for remote connections. Use a role able to create the dedicated **saiko_v1** schema. Run **python manage.py setup** once. It creates the tables and asks for the first owner and business details. If already initialized it refuses to replace the owner. Do not set VERCEL on the workstation.
2. In Vercel → Project → Settings → Environment Variables set **SAIKO_DATABASE_URL** to that database (a pooled connection is supported). On Vercel only, **DATABASE_URL** is accepted as a fallback. Set **SECRET_KEY** to a private, stable random value generated once with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Use different values for preview and production. Never send these values in chat.
3. Deploy the updated branch with the repository root as project root. Open /login over HTTPS. If you see a setup message, confirm that you initialized the same database and the role can access saiko_v1. When both ADMIN_USERNAME and ADMIN_PASSWORD are already configured, Vercel production automatically initializes a missing saiko_v1 schema and first owner on the first request. It never resets an existing account. In this mode you can skip manual initialization. After signing in set your seller name, state and address under Team before issuing invoices. Remove bootstrap credentials from the hosting environment after provisioning. Preview deployments do not initialize a new database. The public schema and any previous databases are untouched. Use a restricted runtime role with schema usage, table read/write and sequence usage after setup.
4. Use PostgreSQL backup tools for hosted data. Run reports.py from a persistent machine connected to the same database. Keep hosted photo uploads small (under 4 MB per request) and upload separately as needed. Deployment does not copy local records. Use the archive procedure below for previous multi-item databases, never deploy private exports.

For hosted use, the SQL adapter serializes write transactions to preserve the existing reservation and accounting rules. Test expected traffic before production rollout.

## Start on one computer

Use Python 3.12. Run from the project folder on a computer with persistent storage.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py setup
python app.py
```

On Windows PowerShell use `.venv\Scripts\Activate.ps1` for activation. Open http://127.0.0.1:8080. Setup prompts for the first owner and business details. It refuses to overwrite an existing installation. Run `python manage.py password` locally to reset a password and end existing sessions for that account.

For offline installation, prepare a wheel directory on a connected machine with matching OS, architecture and Python version using `python -m pip download -r requirements.txt -d wheels`. Copy it over and install using `python -m pip install --no-index --find-links wheels -r requirements.txt`.

## Operating guide

1. **Team** — Owners create branches, switch branches, update seller details and create accounts. Admins manage Sales and Operations staff within their own branch. Use unique usernames across all branches. Set up at least two people for roast verification.
2. **Inventory** — Create green beans and corresponding roasted items in matching units. Set price per unit, stock threshold and opening stock. Add supplier purchase orders, receive them once, log waste and count corrections. Owners may transfer available stock between matching products. For recipes from data/blend_mapping.json, prepare the physical blend in kg first. This consumes source beans once. The app dispatches finished stock. Avoid counting raw components and prepared blends twice.
3. **Customer matching** — In Orders & Invoices, choose Create order and type a name. The app checks the current franchise and assigns a new ID only when the transaction succeeds. Select an ID for ambiguous names or enter a different phone number for a separate person. Confirm shared phones separately. Use Repeat items in order history to copy a previous order.
4. **Orders & Invoices** — Enter items, due date, discount and tax once. Use Active orders to pack and review the saved terms before issuing the invoice. Use Issue invoice now for available stock. Completed and cancelled orders are in History. Stock is reserved immediately where available. Waiting orders receive replenishment in line order, with priority given to the order explicitly linked to a roast. Cancelling before invoicing releases reservations.
5. **Roasting** — Starting consumes input. Complete with measured output, then optionally attach up to six JPEG/PNG/WebP photos, under 12 MiB per request. Another operations user, admin or owner must verify. Rework consumes the held output without deducting green stock twice. Rejected output stays out of stock. Only approved output becomes available.
6. **Dispatch** — Confirm packed quantities, issue the invoice, then dispatch once with tracking. Record delivery issues while in transit. Confirm delivery with a recipient or reference. Returned goods can be discarded or restored by a manager. Record the associated credit separately.
7. **Invoices and payments** — Seller details can be updated in Team. Missing address and state fields are omitted from new PDFs. Issue an invoice for an existing packed order or create a new invoice for available stock. A direct invoice creates a linked order, reserves the stock and still requires packing before dispatch. Each invoice stores a snapshot of seller, customer and line items. Rates are INR per unit. Line amounts round half-up to paise before applying one fixed discount and one percentage tax. Select the PDF to download. Share PDF opens the device share menu when available. Otherwise share the download manually. No automatic messages or real-money transactions are sent. Payment entries record money already received. Use unique transaction references. Managers can post credits and record refunds against negative balances. Delivered orders close at zero balance. Invoice numbering is `F{branch}-INV-{sequence}` using a database-wide sequence. Review numbering, local tax fields and template with your accountant before issuing real invoices. This edition does not file taxes or generate government e-invoices. The bundled PDF fonts support Latin text.
8. **Reports** — Compare billed totals after credits across branches as owner. Product demand uses all delivered order lines, before returns, with a 30-day projection based on the selected rolling average. Dates for business documents use the host date. Operational timestamps use UTC. Schedule `python reports.py` daily with your operating system scheduler for calendar week, month, quarter, half-year and year snapshots on the first day of the next period. Files appear under instance/reports. The script does not email files or backfill missed runs.

## Existing installations

This is a separate installation. Keep your current app and database backed up until reconciliation is complete. Never start a second live order book while migrating. No live data is read automatically.

* Use an authorized read-only PostgreSQL connection for the previous multi-item schema. Run `psql -XAt -v ON_ERROR_STOP=1 -f export_history.sql -o /private/path/history.json` with your usual PG settings. Protect this export as customer and billing data.
* After setup, run `python manage.py import --branch 1 --file /private/path/history.json` once on a **fresh test branch**. The import transaction adds catalogue and physical opening balances and preserves old orders, line items and available invoice payloads in Orders & Invoices → History → Imported order archive. It cannot recover PDFs absent from the source. It never calls the old provider. Opening prices default to zero, so enter rates when ordering.
* Verify item counts, quantities and invoice references. Recreate employees, customer identities and pending orders only after checking their historical stock deductions. Old login hashes, movement history, recipients and receivables are not silently converted. Preserve the old database for full history. Remove test data by switching to a new private data directory, never by overwriting live records.

## Hosting and backups

Set SAIKO_HOME to a private, writable, persistent local directory (defaults to instance/). Use the same setting across all commands. Protect the folder and backups with restricted OS permissions and disk encryption. Avoid network filesystems, ephemeral serverless storage and public file servers. For network access use a private network and a reverse proxy with HTTPS, HTTPS_ONLY=1 and rate limiting. Default listener is loopback only. Login throttling sees the immediate peer IP. Review proxy settings before multi-site use. Do not expose the SQLite file, session key or backup folders.

Use `python manage.py backup --file /private/path/new-backup.sqlite` for a consistent database copy including images. Test restores with the service stopped and a fresh SAIKO_HOME containing the backup as saiko.sqlite. Keep report files separately. No hosted deployment, native Android package, external messaging or live payment processing is included.

## Tests

`python -m unittest discover -s tests -v` uses disposable SQLite databases and synthetic accounts. Run tests outside any live app process. The optional mobile smoke test uses Playwright and a local Chromium installation. Set CHROMIUM_PATH to your browser executable and run `python tests/mobile_smoke.py` from the project root.

## React order tabs

Orders & Invoices uses [Glide Pill Tabs by @henriquegpb](https://21st.dev/@henriquegpb/components/microkit-glide-pill-tabs).
Flask renders the allowed links in `templates/desk.html`. The React entry in
`components/order-tabs.tsx` reads their keys, labels, URLs and current page.
The URL remains authoritative. Without JavaScript the links still work.
The standalone example in `demo.tsx` uses the default categories and local state.
No provider, icons or images are required.

Use Node 22 or newer from the repository root.

```sh
npm ci
npm run build:tabs
```

Commit the generated `static/glide.js` and `static/glide.css` alongside source changes.
Flask serves them directly. The existing site styles live in `static/desk.css`.
Tailwind v4 reads `styles/glide.css` and scans the component without applying a global reset.

### Recreating the setup

The Flask project already has manual shadcn configuration. In a fresh supported
React project, run `npx shadcn@latest init` and select TypeScript. For a plain
Flask host, install the build dependencies with these commands.

```sh
npm install react react-dom clsx tailwind-merge
npm install -D typescript @types/react @types/react-dom esbuild tailwindcss @tailwindcss/cli
mkdir -p components/ui styles lib
```

Use the checked-in `tsconfig.json`, `components.json`, `lib/utils.ts` and build script.
The `@/*` alias points to the repository root. Keeping reusable controls under
`components/ui` makes shadcn CLI output and imports such as
`@/components/ui/microkit-glide-pill-tabs` resolve to the same files.
