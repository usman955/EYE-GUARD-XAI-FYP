# Deploying EyeGuard on the university server

This guide puts EyeGuard on a university server so the website and the Android app work at a fixed
`https://` address, without the laptop. Everything needed is in `deploy/`.

## 1. What to ask the university IT team

| Item | What EyeGuard needs |
|---|---|
| Operating system | Ubuntu 22.04 or 24.04 (or Debian 12) with `sudo` access. Docker is optional. |
| CPU / memory / disk | 4+ CPU cores, at least 4 GB RAM (8 GB if Ollama runs there too), 20 GB free disk. No GPU needed. |
| Domain name | e.g. `eyeguard.<university>.edu.pk`, pointing to the server |
| HTTPS certificate | The university's certificate for that name, or permission to use Let's Encrypt (port 80 open) |
| Open ports | 443 (HTTPS) and 80 (redirect / certificate renewal) from the internet. SSH for you. Nothing else. |
| Outgoing email | SMTP access (university mail server, or smtp.gmail.com on port 587) for verification codes |
| Their own gateway? | If HTTPS ends on a university proxy or load balancer: its IP address, and the header it puts the visitor's IP in |

## 2. Install (Linux server, recommended)

On the server:

```
git clone https://github.com/usman955/EYE-GUARD-XAI-FYP.git eyeguard
cd eyeguard
sudo bash deploy/install_linux.sh eyeguard.<university>.edu.pk
```

The script does the following:
- installs Python, nginx and the CPU version of PyTorch;
- creates a locked-down `eyeguard` system user;
- copies the program to `/opt/eyeguard` and keeps data in `/var/lib/eyeguard` (owner-only);
- starts the `eyeguard` service on `127.0.0.1:8000` and puts nginx in front of it with HTTPS on port 443.

Then:

1. **Settings:** run `sudo nano /etc/eyeguard/eyeguard.env` and fill in the `SMTP_…` lines so
   verification emails are sent. Then run `sudo systemctl restart eyeguard`.
2. **Certificate:** the script creates a temporary self-signed certificate. Replace
   `/etc/eyeguard/tls/fullchain.pem` and `privkey.pem` with the university's certificate, then run
   `sudo systemctl reload nginx`. To use Let's Encrypt instead, follow the `certbot` command the
   script prints.
3. **First sign-in:** run `sudo cat /var/lib/eyeguard/admin_credentials.txt` to get the admin
   password. Sign in at `https://eyeguard.<university>.edu.pk`, change the password on the
   Account page, then delete that file.
4. **Backups:** run `sudo crontab -e` and add
   `30 2 * * * bash /opt/eyeguard/deploy/backup.sh`.
   This takes a daily copy of the database, scans and keys into `/var/backups/eyeguard` and keeps 14.

**Updating** after new commits: run `git pull` in the clone, then run the same install command
again. Data and settings are kept.

**Useful commands**

| Task | Command |
|---|---|
| Service status | `systemctl status eyeguard` |
| Live log | `sudo journalctl -u eyeguard -f` |
| Security log | `sudo tail -f /var/lib/eyeguard/security.log` |
| Restart | `sudo systemctl restart eyeguard` |

## 3. Install with Docker (alternative)

```
cp deploy/eyeguard.env.example deploy/eyeguard.env      # fill in SMTP etc.
docker compose -f deploy/docker-compose.yml up -d --build
```

The container:
- runs as a non-root user with a read-only file system and no extra privileges;
- keeps its data in the `eyeguard-data` volume;
- is published on `127.0.0.1:8000` only.

Put nginx in front of it, using `deploy/nginx-eyeguard.conf` with the certificate paths
adjusted, or use the university's HTTPS proxy.

## 4. If the university provides its own HTTPS gateway

Then nginx is optional. In `/etc/eyeguard/eyeguard.env`, set:

```
EYEGUARD_TRUSTED_PROXIES=<gateway IP address or network>
FORWARDED_ALLOW_IPS=<same address>
EYEGUARD_IP_HEADER=<header with the visitor IP, e.g. x-real-ip or x-forwarded-for>
```

Then make uvicorn listen where the gateway can reach it: change `--host 127.0.0.1` in
`/etc/systemd/system/eyeguard.service`. Allow port 8000 **only from the gateway's address** in
the firewall.

## 5. Point the Android app at the server

Open `mobile/eas.json` and put the address in the `university` profile:

```
"university": { "extends": "preview", "env": { "EXPO_PUBLIC_EYEGUARD_SERVER": "https://eyeguard.<university>.edu.pk" } }
```

Then build:

```
cd mobile
eas build -p android --profile university
```

The installed app opens straight on the university server. Users can still change the address on
the Server screen.

## 6. Settings reference (`/etc/eyeguard/eyeguard.env`)

| Setting | Purpose |
|---|---|
| `EYEGUARD_PUBLIC=1` | Hides the API docs, sends HSTS, no CORS for local pages |
| `EYEGUARD_TRUSTED_PROXIES`, `EYEGUARD_IP_HEADER`, `FORWARDED_ALLOW_IPS` | Which proxy is trusted to report the visitor's IP and HTTPS |
| `EYEGUARD_DATA` | Data folder (database, scans, keys, security log) |
| `DATABASE_URL` | Optional PostgreSQL instead of SQLite |
| `EYEGUARD_ADMIN_EMAIL`, `EYEGUARD_ADMIN_PASSWORD` | First administrator; the password is random if left empty |
| `SMTP_SERVER`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `FROM_EMAIL` | Email for verification codes |
| `EYEGUARD_OTP_DEV=0` | Never print codes in the log on a real server |
| `EYEGUARD_LLM_PROVIDER` | `rules`, `ollama` or `api` |
| `EYEGUARD_API_BASE`, `EYEGUARD_API_MODEL`, `EYEGUARD_API_KEY` | OpenAI-compatible model service (`https://` only) |

**Precedence:** values in this file win over the AI-assistant settings saved from the admin page.

## 7. Troubleshooting

| Symptom | Check |
|---|---|
| `502 Bad Gateway` | The service is still loading the models (about a minute after start), or it stopped. Run `systemctl status eyeguard` and `journalctl -u eyeguard`. |
| Sign-up says the email could not be sent | SMTP settings in `/etc/eyeguard/eyeguard.env`; the university may block port 587 to outside mail servers. |
| Browser warns about the certificate | The temporary self-signed certificate is still in place (step 2). |
| Many users on one campus network get "Too many requests" | Everyone may share one public IP. Raise `rate=` and `burst=` in `/etc/nginx/sites-available/eyeguard`. |
| App says "Cannot reach the server" | Use the exact `https://` address. Check that the phone has internet, and that port 443 is open from outside the campus. |

## Tested

`install_linux.sh` was run end to end on Ubuntu 24.04 with nginx 1.24, and these results were
confirmed through HTTPS:
- HTTP redirects to HTTPS;
- TLS 1.2/1.3 only;
- security headers and HSTS are present, and the API docs are hidden;
- uploads over 26 MB are stopped at nginx;
- spoofed IP headers from clients are ignored;
- analysis, chat streaming and the PDF report work;
- nginx rate limits apply;
- backup and restore work.

The 77 security tests pass with the installed environment. The Docker files were checked with
`docker compose config` but not built in that test, because the test machine could not download
the base image.
