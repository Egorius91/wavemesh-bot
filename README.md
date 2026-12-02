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

For legal document buttons on the shared checkout confirmation screen, configure
`PUBLIC_WEB_URL` in `config.py` to the actual published HTTPS Web origin, without
a path, query, fragment or credentials. The Bot links to `/legal/user-agreement`
and `/legal/privacy-policy` before the confirmation button for both one-time and
recurring checkout. There is no fallback to the private Internal API address.
An unset or invalid value adds no buttons and preserves the existing checkout
and recovery behavior; configure and verify the actual documents before beta
acceptance or opening sales. These buttons do not record a legal edition or
replace original consent evidence. This source change alone does not establish
publication, Telegram delivery, legal approval or payment acceptance.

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
