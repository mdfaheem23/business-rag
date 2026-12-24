#!/usr/bin/env bash
# Deploy to an Ubuntu server (e.g. AWS EC2) with Docker Compose + Caddy for HTTPS.
#
#   ./deploy_ec2.sh <server-ip> <path-to-key.pem>
#
# First run: installs Docker, adds 2 GB swap, writes the server's .env, starts everything.
# Later runs: uploads the latest commit and rebuilds. The server's .env and data are kept.
#
# Uploads only what is committed in git, plus qdrant_db/. Your local .env is never copied:
# the server gets its own .env with only what it needs.
set -euo pipefail

IP="${1:?usage: ./deploy_ec2.sh <server-ip> <path-to-key.pem>}"
KEY="${2:?usage: ./deploy_ec2.sh <server-ip> <path-to-key.pem>}"
cd "$(dirname "$0")"

SSH=(ssh -i "$KEY" -o StrictHostKeyChecking=accept-new "ubuntu@$IP")
SITE="${SITE_ADDRESS:-${IP//./-}.sslip.io}"     # free hostname that points at the IP, e.g. 1-2-3-4.sslip.io

if [ -n "$(git status --porcelain)" ]; then
  echo "You have uncommitted changes. Only committed files are deployed; commit first." >&2
  exit 1
fi
set -a; source .env; set +a                     # GROQ_API_KEY, DEMO_PASSWORD, APP_ADMIN_PASSWORD

echo "==> 1/5 Docker and swap (first run only)"
"${SSH[@]}" 'bash -s' <<'REMOTE'
set -e
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker ubuntu
fi
if ! swapon --show | grep -q /swapfile; then      # 4 GB RAM is tight while building; swap avoids crashes
  sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
  sudo mkswap /swapfile >/dev/null && sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi
mkdir -p ~/app
REMOTE

echo "==> 2/5 Upload code ($(git rev-parse --short HEAD)) and search index"
git archive HEAD | "${SSH[@]}" 'tar -x -C ~/app'
tar --exclude .lock -c qdrant_db | "${SSH[@]}" 'tar -x -C ~/app'

echo "==> 3/5 Server .env (created once, then kept)"
if ! "${SSH[@]}" 'test -f ~/app/.env'; then
  umask 077
  { echo "GROQ_API_KEY=$GROQ_API_KEY"
    echo "JWT_SECRET=$(python3 -c 'import secrets; print(secrets.token_hex(32))')"   # new secret for the server
    echo "SITE_ADDRESS=$SITE"
    [ -n "${DEMO_PASSWORD:-}" ] && echo "DEMO_PASSWORD=$DEMO_PASSWORD"
  } | "${SSH[@]}" 'umask 077; cat > ~/app/.env'
fi

echo "==> 4/5 Build and start (first build takes ~10 min)"
"${SSH[@]}" 'cd ~/app && sudo docker compose -f compose.yaml -f compose.prod.yaml up -d --build --remove-orphans && sudo docker image prune -f >/dev/null'

echo "==> 5/5 Admin user"
if [ -n "${APP_ADMIN_PASSWORD:-}" ]; then
  printf '%s' "$APP_ADMIN_PASSWORD" | "${SSH[@]}" 'cd ~/app && sudo docker compose exec -T backend python -c "
import sys
from business_rag.backend.ledger import Ledger
from pwdlib import PasswordHash
Ledger().upsert_user(\"admin\", PasswordHash.recommended().hash(sys.stdin.read()), \"Management\")
print(\"admin ready\")"'
fi

SITE="$("${SSH[@]}" 'grep "^SITE_ADDRESS=" ~/app/.env | cut -d= -f2')"   # the address the server actually uses
echo
echo "Done: https://$SITE   (the first HTTPS visit can take ~30 s while Caddy gets the certificate)"
