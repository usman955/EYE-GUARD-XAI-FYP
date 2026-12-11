#!/usr/bin/env bash
# Install or update EyeGuard on an Ubuntu/Debian server (run from the project folder):
#
#     sudo bash deploy/install_linux.sh eyeguard.your-university.edu.pk
#
# What it does
#   /opt/eyeguard          program files (code, website, models) and a Python virtual environment
#   /var/lib/eyeguard      data: database, scans, keys, security log (owner: eyeguard, mode 700)
#   /etc/eyeguard          settings (eyeguard.env, mode 600) and the TLS certificate
#   systemd service        eyeguard.service, runs as the unprivileged user "eyeguard"
#   nginx                  HTTPS on port 443, redirects port 80
# Running it again updates the program and keeps the data and settings.
set -euo pipefail

DOMAIN="${1:-}"
if [[ -z "$DOMAIN" ]]; then
  echo "Usage: sudo bash deploy/install_linux.sh <domain name of the server>"; exit 1
fi
if [[ $EUID -ne 0 ]]; then echo "Run with sudo."; exit 1; fi
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP=/opt/eyeguard DATA=/var/lib/eyeguard ETC=/etc/eyeguard
for m in best.pt glaucoma_specialist.pt hr_specialist.pt other_gate.pt; do
  [[ -f "$SRC/backend/models/$m" ]] || { echo "Missing model file backend/models/$m"; exit 1; }
done

echo "==> System packages"
if command -v apt-get >/dev/null; then
  apt-get update -q
  DEBIAN_FRONTEND=noninteractive apt-get install -y -q python3 python3-venv python3-pip nginx openssl rsync
fi

echo "==> Service user and folders"
id eyeguard >/dev/null 2>&1 || useradd --system --home-dir "$DATA" --shell /usr/sbin/nologin eyeguard
install -d -m 755 "$APP"
install -d -m 700 -o eyeguard -g eyeguard "$DATA"
install -d -m 700 "$ETC" "$ETC/tls"

echo "==> Program files"
rsync -a --delete \
  --exclude '.git' --exclude '__pycache__' --exclude '*.pyc' \
  --exclude 'backend/.env' --exclude 'backend/data' --exclude 'backend/llm_config.json' \
  --exclude 'backend/public_url.txt' --exclude 'backend/models/*.part*' --exclude 'backend/models/_old' \
  "$SRC/backend" "$SRC/frontend" "$SRC/deploy" "$APP/"
install -d -m 755 "$APP/training"            # the model code shares the image preprocessing with training
install -m 644 "$SRC/training/config.py" "$SRC/training/preprocessing.py" "$APP/training/"
chown -R root:root "$APP/backend" "$APP/frontend" "$APP/deploy" "$APP/training"
rm -f "$APP/deploy/eyeguard.env"
chmod -R go-w "$APP"

echo "==> Python environment (CPU version of PyTorch)"
[[ -x "$APP/venv/bin/python" ]] || python3 -m venv "$APP/venv"
"$APP/venv/bin/pip" install -q --upgrade pip
"$APP/venv/bin/pip" install -q torch torchvision --index-url https://download.pytorch.org/whl/cpu \
  || { echo "    PyTorch CPU download site unreachable: installing the default (larger) build instead";
       "$APP/venv/bin/pip" install -q torch torchvision; }
"$APP/venv/bin/pip" install -q -r "$APP/backend/requirements.txt"

echo "==> Settings"
if [[ ! -f "$ETC/eyeguard.env" ]]; then
  install -m 600 "$SRC/deploy/eyeguard.env.example" "$ETC/eyeguard.env"
  echo "    created $ETC/eyeguard.env - fill in the email (SMTP) settings, then: sudo systemctl restart eyeguard"
fi

echo "==> HTTPS certificate"
if [[ ! -f "$ETC/tls/fullchain.pem" ]]; then
  openssl req -x509 -nodes -newkey rsa:2048 -days 30 -subj "/CN=$DOMAIN" \
    -addext "subjectAltName=DNS:$DOMAIN" -keyout "$ETC/tls/privkey.pem" -out "$ETC/tls/fullchain.pem" 2>/dev/null
  chmod 600 "$ETC/tls/privkey.pem"
  echo "    TEMPORARY self-signed certificate created (browsers will warn)."
  echo "    Replace $ETC/tls/fullchain.pem and privkey.pem with the university's certificate,"
  echo "    or run: sudo apt install certbot && sudo certbot certonly --webroot -w /var/www/html -d $DOMAIN"
  echo "    and point the two paths in /etc/nginx/sites-available/eyeguard to /etc/letsencrypt/live/$DOMAIN/."
fi

echo "==> nginx"
sed "s/eyeguard\.example\.edu\.pk/$DOMAIN/g" "$SRC/deploy/nginx-eyeguard.conf" > /etc/nginx/sites-available/eyeguard
[[ -f /proc/net/if_inet6 ]] || sed -i '/\[::\]/d' /etc/nginx/sites-available/eyeguard   # server without IPv6
ln -sf /etc/nginx/sites-available/eyeguard /etc/nginx/sites-enabled/eyeguard
rm -f /etc/nginx/sites-enabled/default
nginx -t

echo "==> Service"
install -m 644 "$SRC/deploy/eyeguard.service" /etc/systemd/system/eyeguard.service
if command -v systemctl >/dev/null && [[ -d /run/systemd/system ]]; then
  systemctl daemon-reload
  systemctl enable --now eyeguard
  systemctl restart eyeguard
  systemctl reload nginx || systemctl restart nginx
  echo "==> Waiting for the server to load the models..."
  for _ in $(seq 1 90); do
    if curl -fsS http://127.0.0.1:8000/api/health >/dev/null 2>&1; then break; fi; sleep 2
  done
  curl -fsS http://127.0.0.1:8000/api/health && echo
  echo
  echo "EyeGuard is running: https://$DOMAIN"
  echo "First-time admin password (if generated): sudo cat $DATA/admin_credentials.txt"
  echo "Logs: sudo journalctl -u eyeguard -f      Security log: sudo tail $DATA/security.log"
else
  echo "systemd is not available here. Start manually:"
  echo "  sudo -u eyeguard env \$(grep -v '^#' $ETC/eyeguard.env | xargs) $APP/venv/bin/uvicorn app:app --app-dir $APP/backend ..."
fi

echo "==> Firewall"
if command -v ufw >/dev/null; then
  ufw allow 'Nginx Full' >/dev/null || true
  echo "    ufw: ports 80/443 allowed. Port 8000 stays closed (EyeGuard listens on 127.0.0.1 only)."
fi
