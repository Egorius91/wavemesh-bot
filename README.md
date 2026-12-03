# WaveMesh Bot

Telegram bot for managing user access, tariffs, payments, referrals, broadcasts, and server-side connection records through an admin panel.

## Features

- Telegram user interface.
- Telegram admin panel.
- User, tariff, trial, referral, and broadcast management.
- Payment provider modules.
- Server records and access record management.
- SQLite database with automatic migrations.
- Ubuntu/systemd deployment through `install.sh`.

## One-command install on Ubuntu 24.04

Run as root on a clean VPS:

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/Egorius91/wavemesh-bot/main/install.sh)
```

The installer will ask for:

- repository URL;
- branch;
- Telegram `BOT_TOKEN`;
- admin Telegram IDs.

It installs system packages, creates a `wavemesh` system user, clones the project into `/opt/wavemesh-bot`, creates a Python virtual environment, writes `config.py`, installs a systemd service, runs migrations, and starts the bot.

## Service commands

```bash
systemctl status wavemesh-bot
journalctl -u wavemesh-bot -f
systemctl restart wavemesh-bot
systemctl stop wavemesh-bot
```

## Development setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp config.example.py config.py
python main.py
```

Before deployment, edit `config.py` and set real values for:

- `BOT_TOKEN`
- `ADMIN_IDS`
- `GITHUB_REPO_URL`
- payment provider settings
- server settings through the admin panel

For a new document-bound checkout, configure `PUBLIC_WEB_URL` in `config.py`
to the owner-approved published HTTPS Web origin, without a path, query, fragment
or credentials. The Bot displays `/legal/user-agreement`, `/legal/privacy-policy`
and the explicit document action before one-time or recurring confirmation.
There is no fallback to the private Internal API address. An unset or invalid
origin leaves a prepared purchase unconfirmed with cancellation available;
existing/unknown-payment recovery remains available.

Deploy the matching SaaS metadata/witness API before this client. Fresh preparation
reads its existing `catalog:read` endpoint `catalog/checkout-legal-documents` and
requires the complete metadata to match `bot/services/checkout-legal-manifest.json`.
The original selection is frozen in the prepared payload; PREPARED alone is not
a customer's accepted payment or server consent receipt. Explicit confirmation
rechecks metadata before the one durable claim/POST. Changed or unavailable
documents cannot replace the original selection or trigger another POST.

The Bot manifest is a pinned copy of the reviewed canonical SaaS manifest. Update
its documented hash/vectors with approved source changes; never overwrite pending
payloads with a new edition. Older payloads remain unmodified. Before paid-beta
sales the deployed API must enforce `CHECKOUT_LEGAL_CONSENT_REQUIRED=true`, and
actual publication, matching documents, Telegram delivery and the bound durable
receipt must be verified. Local tests or a draft hash do not establish owner legal
approval, real customer consent, deployment or payment acceptance.

## Panel TLS trust

HTTPS panel requests and public subscription downloads verify both the certificate
chain and the requested hostname using the Python/aiohttp process trust store.
An untrusted or mismatched certificate fails before HTTP credentials are sent.
IP-based cookie authentication and explicitly configured HTTP records retain
their existing behavior.

For a private CA, configure the service's system trust store or provide a CA
bundle through `SSL_CERT_FILE` before starting the Python process. This is
process-wide trust: preserve the public CA roots needed by Telegram and payment
providers as well. The configured panel hostname/IP must match the certificate's
subject alternative name. There is no application option to disable verification.
Certificate/trust-store changes require their own operational deployment review.

## Production files

Default project directory:

```text
/opt/wavemesh-bot
```

Default SQLite database:

```text
/opt/wavemesh-bot/database/wavemesh_bot.db
```

Application log:

```text
/opt/wavemesh-bot/logs/bot.log
```

Automatic backups:

```text
/opt/wavemesh-bot/backup/
```

## First manual smoke test

After installation:

1. Open the Telegram bot.
2. Send `/start`.
3. Confirm that the main page renders.
4. Confirm that the admin panel button appears for your admin ID.
5. Add a server in the admin panel.
6. Add a tariff.
7. Create a test key.
8. Check service logs.

## Notes

This codebase is intended to be a standalone bot. External branded admin-agent integrations are intentionally removed.
