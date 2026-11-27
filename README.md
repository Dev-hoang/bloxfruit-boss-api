# TREXHUB Python (Android / Termux)

Python standard-library implementation; no pip packages required.

## Features
- Boss scanner API: `GET/POST /boss/<BossType>?key=...`
- TTL expiration for boss records
- Register/login/logout and RAM-only sessions
- Owner/admin/user roles and permission management
- Private upload, raw view and download
- Responsive basic web panel

## Android / Termux setup
```bash
pkg update
pkg install python
termux-setup-storage
mkdir -p /sdcard/trexhub
# Extract this project into /sdcard/trexhub
cd /sdcard/trexhub
export PORT=8080
export TTL=300
export API_KEY='trexhubnew'
export OWNER_USERNAME='hoang'
export OWNER_PASSWORD='hoang@2k13'
python server.py
```
Open `http://127.0.0.1:8080` in Chrome on the same phone.
Stop with `CTRL+C`.

## Boss API
```bash
curl 'http://127.0.0.1:8080/boss/Darkbeard?key=YOUR_API_KEY'
curl -X POST 'http://127.0.0.1:8080/boss/Darkbeard?key=YOUR_API_KEY' \
  -H 'Content-Type: application/json' \
  -d '{"data":[{"JobId":"T-REXHUB|sample","PlaceId":4442272183,"Players":3,"Sea":"2","Type":"Darkbeard"}]}'
```
The server stores JobId exactly as received and does not decode it. POST route type and record `Type` must be one of the supported boss names.

## Important security notes
- The owner is seeded only when `data/users.json` is empty. The initial password is printed once if `OWNER_PASSWORD` is not set. Save it immediately.
- Passwords use PBKDF2-HMAC-SHA256 with per-user random salts (stronger than the originally specified fixed-salt SHA-256).
- Sessions are in RAM and expire when the server restarts.
- This starter uses plain HTTP for local testing. Do not expose it to the public internet without HTTPS, rate limiting, hardened session handling, backups, and review.
- The API key is a shared secret. Do not put it in public repositories or screenshots.
- Max JSON request body: 2 MiB.
- For production, use a reverse proxy with TLS and add rate limiting / CSRF protections before public deployment.


## Render + Discord webhook

On Render, create a Python Web Service with Start Command `python server.py`.
No third-party packages are required. Configure `API_KEY`, `OWNER_USERNAME`,
and `OWNER_PASSWORD` as Render environment variables.

Discord webhooks from the supplied Webhook.txt were exposed in the uploaded
source. Revoke/regenerate them in Discord, then store the NEW URLs only in
Render Environment Variables. Never commit webhook URLs to GitHub.

Use per-boss variables such as:
`DISCORD_WEBHOOK_RIPINDRA`, `DISCORD_WEBHOOK_DOUGHKING`,
`DISCORD_WEBHOOK_DARKBEARD`, `DISCORD_WEBHOOK_CURSEDCAPTAIN`,
`DISCORD_WEBHOOK_TYRANTOFTHE SKIES` (actual variable: `DISCORD_WEBHOOK_TYRANTOFSKIES`),
`DISCORD_WEBHOOK_FULLMOON`, `DISCORD_WEBHOOK_NEARMOON`,
`DISCORD_WEBHOOK_MIRAGE`, `DISCORD_WEBHOOK_KITSUNEISLAND`,
`DISCORD_WEBHOOK_PREHISTORICISLAND`, `DISCORD_WEBHOOK_FRUITS`,
`DISCORD_WEBHOOK_HAKILEGENDARY`, `DISCORD_WEBHOOK_BERRY`,
`DISCORD_WEBHOOK_SWORDLEGENDARY`. Optional fallback: `DISCORD_WEBHOOK_DEFAULT`.

After a valid POST /boss/<type>?key=... is stored, the server sends a Discord
embed containing boss type, player count, world, name, JobId and PlaceId.
A webhook failure is logged and does not cancel the API response.

IMPORTANT: The scanner in Webhook.txt points to localhost and omits the API
key in its POST URL. Change its API base to your Render service URL and add
`?key=<API_KEY>` to each boss POST URL. `127.0.0.1` inside Roblox refers to
the player's own device, not your Render service.

Render local disk can be ephemeral. Attach a persistent disk for `data/`
or move JSON/uploads to persistent storage, otherwise redeploys may erase it.


## Discord Webhook dashboard

1. Deploy the service and sign in with the owner account.
2. Open Admin panel and scroll to Discord Webhook theo boss.
3. Paste a NEW Discord webhook URL in the field for each boss, then save.
4. Each boss notification is sent to the URL configured for that boss.
5. Saved webhook URLs are stored in `data/webhooks.json` and are never returned to the browser after saving. Keep `data/` on a persistent Render disk.

The uploaded `Webhook.txt` contained live webhook URLs. Revoke and regenerate those URLs in Discord before use. Do not paste old exposed URLs into the dashboard.

Owner defaults for this build are `hoang` / `hoang@2k13`; set the same values as Render Environment Variables. The owner is only seeded when `data/users.json` is empty. If an old database already exists, changing environment variables does not reset the existing password.

For public deployment, use Render HTTPS, persistent storage, strong unique credentials, rate limiting and CSRF protection. This starter server is not a fully hardened production authentication system.
