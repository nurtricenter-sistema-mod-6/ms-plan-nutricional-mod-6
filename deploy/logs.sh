#!/usr/bin/env bash
# Logs de producción de ms-plan-nutricional desde la terminal (alternativa a Dozzle, puerto 8080).
#
# Uso:  bash ~/ms-plan-nutricional/deploy/logs.sh [SERVICIO] [OPCIONES de docker compose logs]
#   SERVICIO   plan_nutricional_api (por defecto), plan_nutricional_db, plan_nutricional_migrate o dozzle
#   OPCIONES   por defecto: -f --tail=200 (sigue en vivo). Ejemplo sin seguir: logs.sh plan_nutricional_api --tail=30
set -euo pipefail

BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SERVICIO="${1:-plan_nutricional_api}"
if [ "$#" -gt 0 ]; then
    shift
fi
if [ "$#" -eq 0 ]; then
    set -- -f --tail=200
fi

docker compose --env-file "$BASE_DIR/.env" -f "$BASE_DIR/deploy/docker-compose.prod.yml" \
    logs "$@" "$SERVICIO"
