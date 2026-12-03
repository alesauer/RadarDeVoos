#!/bin/sh
set -e
# Aplica migrações apenas no serviço da API (RUN_MIGRATIONS=1), evitando corrida entre containers.
if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
  flask --app wsgi db upgrade
fi
exec "$@"
