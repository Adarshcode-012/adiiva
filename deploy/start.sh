#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${1:?Pass the current EC2 public IPv4}"
umask 077
if ! swapon --show=NAME --noheadings | grep -q .; then
  if ! sudo test -e /adiiva.swap; then
    sudo install -m 600 /dev/null /adiiva.swap
    sudo dd if=/dev/zero of=/adiiva.swap bs=1M count=2048 status=none
    sudo mkswap /adiiva.swap
  fi
  sudo swapon /adiiva.swap
  grep -q '^/adiiva.swap ' /etc/fstab || echo '/adiiva.swap none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi
sudo systemctl enable --now docker
if [[ ! -e .env ]]; then
  read -rs -p 'Groq Free key (hidden): ' key
  printf '\n'
  [[ -n "$key" ]] || exit 1
  {
    for var in DB_SECRET API_SECRET WORKER_SECRET REVIEW_TOKEN DEMO_TOKEN; do
      printf '%s=%s\n' "$var" "$(openssl rand -hex 32)"
    done
    printf 'GROQ_API_KEY=%s\n' "$key"
  } >.env
  unset key
fi
chmod 600 .env
public="https://adiiva.$1.sslip.io"
export SITE="$public, https://$1.sslip.io"
compose=(sudo env SITE="$SITE" docker compose -f compose.yaml -f compose.edge.yaml)
"${compose[@]}" up --build -d --wait --wait-timeout 300
if ! curl -fsS --retry 8 --retry-all-errors --retry-delay 5 "$public/health"; then
  export SITE="http://$1"
  public="$SITE"
  sudo env SITE="$SITE" docker compose -f compose.yaml -f compose.edge.yaml up -d --no-deps edge
  curl -fsS "$public/health"
  echo "HTTP fallback is for public reading only. Do not send credentials."
fi
printf '\n%s\n' "$public"
