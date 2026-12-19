#!/usr/bin/env bash
# Actualiza y levanta ms-plan-nutricional en el servidor.
# Lo invoca GitHub Actions por SSH después de publicar la imagen en Docker Hub.
#
# Uso:  bash ~/ms-plan-nutricional/deploy/deploy.sh [TAG] [IMAGEN]
#   TAG     tag de la imagen (GitHub Actions pasa el SHA del commit). Por defecto: latest
#   IMAGEN  repositorio en Docker Hub. Por defecto: betonavarro/ms-plan-nutricional-mod-6
set -euo pipefail

TAG="${1:-latest}"
IMAGE="${2:-betonavarro/ms-plan-nutricional-mod-6}"
BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$BASE_DIR/.env"
COMPOSE_FILE="$BASE_DIR/deploy/docker-compose.prod.yml"
NETWORK="nurtricenter_net"

if [ ! -f "$ENV_FILE" ]; then
    echo "ERROR: no existe $ENV_FILE. Ejecuta primero deploy/setup-server.sh" >&2
    exit 1
fi

# El puerto publicado puede cambiarse en el .env (API_PORT); el health check lo sigue.
API_PORT="$(grep -E '^API_PORT=' "$ENV_FILE" | cut -d= -f2 || true)"
HEALTH_URL="http://localhost:${API_PORT:-8000}/health"
DOZZLE_PORT="$(grep -E '^DOZZLE_PORT=' "$ENV_FILE" | cut -d= -f2 || true)"
DOZZLE_URL="http://localhost:${DOZZLE_PORT:-8080}/healthcheck"
DOZZLE_DIR="$BASE_DIR/dozzle"
DOZZLE_IMAGE="amir20/dozzle:v11" # misma versión que deploy/docker-compose.prod.yml

compose() {
    docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" "$@"
}

echo "==> Desplegando $IMAGE:$TAG"

# La red es externa (la comparte todo NUR-TRICENTER): se crea solo si todavía no existe.
if ! docker network inspect "$NETWORK" >/dev/null 2>&1; then
    echo "==> Creando la red $NETWORK"
    docker network create "$NETWORK"
fi

# Monitoreo (Dozzle): la primera vez crea el usuario admin con una contraseña aleatoria que queda en el .env
# (DOZZLE_PASSWORD) y su hash en dozzle/users.yml. Las siguientes veces no toca nada.
if [ ! -f "$DOZZLE_DIR/users.yml" ]; then
    echo "==> Creando el usuario admin de Dozzle"
    mkdir -p "$DOZZLE_DIR"
    if ! grep -qE '^DOZZLE_PASSWORD=' "$ENV_FILE"; then
        printf '\n# Login de Dozzle (logs en vivo, puerto DOZZLE_PORT), usuario admin.\nDOZZLE_PASSWORD=%s\n' \
            "$(openssl rand -hex 12)" >> "$ENV_FILE"
    fi
    DOZZLE_PASSWORD="$(grep -E '^DOZZLE_PASSWORD=' "$ENV_FILE" | cut -d= -f2-)"
    printf '%s' "$DOZZLE_PASSWORD" \
        | docker run -i --rm "$DOZZLE_IMAGE" generate admin --name Admin --email admin@nurtricenter.local \
        > "$DOZZLE_DIR/users.yml.tmp"
    mv "$DOZZLE_DIR/users.yml.tmp" "$DOZZLE_DIR/users.yml"
    chmod 600 "$DOZZLE_DIR/users.yml"
fi

export TAG IMAGE
echo "==> Descargando imágenes"
compose pull
echo "==> Levantando contenedores (migración Alembic + API + Dozzle)"
compose up -d --remove-orphans

echo "==> Esperando $HEALTH_URL"
API_OK=false
for _ in $(seq 1 30); do
    if curl -fsS "$HEALTH_URL" >/dev/null 2>&1; then
        API_OK=true
        break
    fi
    sleep 2
done

if [ "$API_OK" != true ]; then
    echo "ERROR: la API no respondió en $HEALTH_URL" >&2
    compose logs --tail=50 plan_nutricional_api >&2
    exit 1
fi
echo "==> OK API: $(curl -fsS "$HEALTH_URL")"

echo "==> Esperando el monitoreo en $DOZZLE_URL"
for _ in $(seq 1 15); do
    if curl -fsS "$DOZZLE_URL" >/dev/null 2>&1; then
        echo "==> OK monitoreo: Dozzle responde (login: admin / DOZZLE_PASSWORD del .env)"
        compose ps
        docker image prune -f >/dev/null
        exit 0
    fi
    sleep 2
done

echo "ERROR: Dozzle no respondió en $DOZZLE_URL" >&2
compose logs --tail=30 dozzle >&2
exit 1
