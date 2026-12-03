# Mesma versão do Postgres do docker-compose (pg_dump precisa ser >= servidor).
FROM postgres:16-alpine
RUN apk add --no-cache aws-cli tzdata
COPY backup.sh /usr/local/bin/backup.sh
RUN chmod +x /usr/local/bin/backup.sh
VOLUME ["/backups"]
ENTRYPOINT ["/usr/local/bin/backup.sh"]
