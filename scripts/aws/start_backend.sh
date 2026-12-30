#!/usr/bin/env bash
# Runs on the web instance: starts the backend, or updates it. See web.yaml in "infrastructure".
#   start_backend.sh <SSM parameter with the settings> <region>
set -euo pipefail

SETTINGS=$1 REGION=$2
COMPOSE=/usr/libexec/docker/cli-plugins/docker-compose
cd "$(dirname "$0")/../.."

if ! command -v docker > /dev/null; then dnf install -y docker; fi
systemctl enable --now docker
if [ ! -x "$COMPOSE" ]; then
  mkdir -p "$(dirname "$COMPOSE")"
  curl -fsSL -o "$COMPOSE.new" \
    https://github.com/docker/compose/releases/download/v2.40.3/docker-compose-linux-x86_64
  chmod +x "$COMPOSE.new" && mv "$COMPOSE.new" "$COMPOSE"
fi

aws ssm get-parameter --name "$SETTINGS" --region "$REGION" \
  --query Parameter.Value --output text > .env
IMAGE=$(sed -n 's/^BACKEND_IMAGE=//p' .env)
aws ecr get-login-password --region "$REGION" |
  docker login --username AWS --password-stdin "${IMAGE%%/*}"

docker compose pull --quiet
# A paused database needs a moment to wake up.
for attempt in 1 2 3 4 5; do
  if docker compose run --rm web python manage.py migrate --noinput; then break; fi
  [ "$attempt" -lt 5 ] || exit 1
  sleep 20
done
docker compose up -d --no-build --remove-orphans
docker image prune -f > /dev/null
echo "The backend is running."
