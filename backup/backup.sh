#!/bin/sh
# Backup do PostgreSQL do Radar de Passagens.
#
# - Um pg_dump (formato custom, comprimido) por dia, às BACKUP_HOUR (fuso APP_TIMEZONE),
#   e um na subida do serviço se não houver backup das últimas 24h.
# - Cada arquivo é conferido com pg_restore -l antes de valer.
# - Guarda BACKUP_KEEP_DAYS dias no volume /backups.
# - Opcional: envia cada arquivo a um bucket S3 compatível (AWS, R2, B2, MinIO).
# - Registra sucesso ou falha na tabela system_events (tela Saúde do sistema + alerta).
#
# Uso: backup.sh            (laço diário, padrão do container)
#      backup.sh now        (um backup agora)
set -u

export PGHOST="${POSTGRES_HOST:-database}"
export PGPORT="${POSTGRES_PORT:-5432}"
export PGUSER="${POSTGRES_USER:-radar}"
export PGDATABASE="${POSTGRES_DB:-radar}"
export PGPASSWORD="${POSTGRES_PASSWORD:-}"
export TZ="${APP_TIMEZONE:-America/Sao_Paulo}"

DIR="${BACKUP_DIR:-/backups}"
KEEP_DAYS="${BACKUP_KEEP_DAYS:-14}"
HOUR="${BACKUP_HOUR:-4}"
ERR_FILE="${TMPDIR:-/tmp}/radar-backup.err"

log() { echo "$(date '+%Y-%m-%d %H:%M:%S') backup: $*"; }

json_escape() { printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g' | tr '\n\r\t' '   '; }

# record <info|error> <mensagem> <json>
record() {
  psql -q -X -v ON_ERROR_STOP=1 -v level="$1" -v msg="$2" -v detail="$3" >/dev/null 2>&1 <<'SQL' \
    || log "não foi possível registrar o evento no banco (a migração já rodou?)"
INSERT INTO system_events (created_at, level, source, message, detail)
VALUES (now(), :'level', 'backup', :'msg', CAST(:'detail' AS json));
SQL
}

upload() {
  file="$1"
  [ -n "${BACKUP_S3_BUCKET:-}" ] || return 0
  if ! command -v aws >/dev/null 2>&1; then
    echo "aws-cli não instalado" >"$ERR_FILE"
    return 1
  fi
  export AWS_ACCESS_KEY_ID="${BACKUP_S3_ACCESS_KEY_ID:-${AWS_ACCESS_KEY_ID:-}}"
  export AWS_SECRET_ACCESS_KEY="${BACKUP_S3_SECRET_ACCESS_KEY:-${AWS_SECRET_ACCESS_KEY:-}}"
  export AWS_DEFAULT_REGION="${BACKUP_S3_REGION:-${AWS_DEFAULT_REGION:-us-east-1}}"
  target="s3://${BACKUP_S3_BUCKET}/${BACKUP_S3_PREFIX:-radar}/$(basename "$file")"
  if [ -n "${BACKUP_S3_ENDPOINT:-}" ]; then
    aws s3 cp --only-show-errors --endpoint-url "$BACKUP_S3_ENDPOINT" "$file" "$target" 2>"$ERR_FILE"
  else
    aws s3 cp --only-show-errors "$file" "$target" 2>"$ERR_FILE"
  fi
}

run_backup() {
  mkdir -p "$DIR"
  stamp="$(date '+%Y%m%d-%H%M%S')"
  name="radar-$stamp.dump"
  file="$DIR/$name"
  log "iniciando $name"
  if pg_dump -Fc -Z 6 -f "$file.partial" 2>"$ERR_FILE" && pg_restore -l "$file.partial" >/dev/null 2>>"$ERR_FILE"; then
    mv "$file.partial" "$file"
    size="$(wc -c <"$file" | tr -d ' ')"
    find "$DIR" -maxdepth 1 -type f -name 'radar-*.dump' -mtime +"$KEEP_DAYS" -exec rm -f {} \;
    kept="$(find "$DIR" -maxdepth 1 -type f -name 'radar-*.dump' | wc -l | tr -d ' ')"
    uploaded=false
    if [ -n "${BACKUP_S3_BUCKET:-}" ]; then
      if upload "$file"; then
        uploaded=true
      else
        err="$(tail -c 400 "$ERR_FILE" | tr '\n' ' ')"
        log "envio ao S3 falhou: $err"
        record error "Backup $name gravado no servidor, mas o envio ao S3 falhou: $err" \
          "{\"file\":\"$name\",\"error\":\"$(json_escape "$err")\"}"
      fi
    fi
    log "ok $name ($size bytes, $kept arquivos guardados, s3=$uploaded)"
    record info "Backup concluído: $name" \
      "{\"file\":\"$name\",\"bytes\":$size,\"kept\":$kept,\"keep_days\":$KEEP_DAYS,\"uploaded\":$uploaded}"
    return 0
  fi
  err="$(tail -c 400 "$ERR_FILE" | tr '\n' ' ')"
  rm -f "$file.partial"
  log "FALHOU: $err"
  record error "Backup falhou: $err" "{\"error\":\"$(json_escape "$err")\"}"
  return 1
}

wait_db() {
  until pg_isready -q; do
    log "aguardando o banco"
    sleep 5
  done
}

seconds_until_next() {
  h="$(date +%H)"; m="$(date +%M)"; s="$(date +%S)"
  h="${h#0}"; m="${m#0}"; s="${s#0}"
  now=$((h * 3600 + m * 60 + s))
  delay=$(( (HOUR * 3600 - now + 86400) % 86400 ))
  [ "$delay" -lt 60 ] && delay=$((delay + 86400))
  echo "$delay"
}

case "${1:-loop}" in
  now)
    wait_db
    run_backup
    exit $?
    ;;
  loop) ;;
  *)
    echo "uso: backup.sh [now]" >&2
    exit 2
    ;;
esac

wait_db
if [ -z "$(find "$DIR" -maxdepth 1 -type f -name 'radar-*.dump' -mmin -1440 2>/dev/null | head -n 1)" ]; then
  log "nenhum backup nas últimas 24h: fazendo um agora"
  run_backup
fi
while true; do
  delay="$(seconds_until_next)"
  log "próximo backup em $((delay / 60)) min (às ${HOUR}h, $TZ)"
  sleep "$delay"
  wait_db
  run_backup
done
