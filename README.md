# Radar de Passagens

SaaS para monitorar preços de passagens aéreas e avisar o usuário quando surge uma oportunidade.
Produção: `https://radar.gooses.cc`.

Documentação do produto: [requisitos.md](requisitos.md), [stack.md](stack.md), [apis.md](apis.md), [ux.md](ux.md).

## Estrutura

```text
frontend/   React + Vite + TypeScript, PWA, servido por Nginx
backend/    Flask (Blueprints), SQLAlchemy, Flask-Migrate/Alembic, Celery
  app/config/        configuração por variáveis de ambiente
  app/routes/        Blueprints HTTP (/api, /api/v1/...)
  app/models/        modelos SQLAlchemy
  app/services/      regras de negócio (compartilhadas por API e tarefas)
  app/integrations/  clientes externos (Ignav, Resend, Evolution, Google)
  app/tasks/         tarefas Celery
  app/celery_app.py  instância Celery + agenda do Beat
  migrations/        migrações Alembic
docker-compose.yml  frontend, backend, worker, scheduler, redis, database
```

## Rodando localmente

Pré-requisito: Docker com Compose v2.

```bash
cp .env.example .env      # ajuste POSTGRES_PASSWORD e os segredos
docker compose up -d --build
```

| Serviço | Endereço |
|---|---|
| App (frontend + proxy para `/api`) | http://localhost:8080 |
| API direta | http://localhost:5000/api/health |

As portas são publicadas apenas em `127.0.0.1`, pelo `docker-compose.override.yml` (carregado só localmente; o Dokploy usa apenas o `docker-compose.yml`). PostgreSQL e Redis não têm porta publicada.

### Health-checks

- `GET /api/health`: liveness do processo HTTP (usado pelo healthcheck do container).
- `GET /api/health/ready`: verifica PostgreSQL e Redis; responde 503 se algum falhar.

### Desenvolvimento do frontend com hot reload

```bash
cd frontend
npm install
npm run dev               # http://localhost:5173, /api encaminhado para localhost:5000
```

### Testes do backend

```bash
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

## Migrações

O serviço `backend` roda `flask db upgrade` ao iniciar (`RUN_MIGRATIONS=1`); worker e scheduler não, para evitar corrida.
Para criar uma migração depois de alterar modelos:

```bash
docker compose exec backend flask --app wsgi db migrate -m "descrição"
```

Novos modelos precisam ser importados em `backend/app/models/__init__.py`.

## Celery

- `worker`: `celery -A app.celery_app worker`. Pode ser escalado (`docker compose up -d --scale worker=3`).
- `scheduler`: `celery -A app.celery_app beat`. Mantenha **uma única instância** para não duplicar agendamentos.
- A agenda fica em `beat_schedule` em `backend/app/celery_app.py` (hoje só um `heartbeat` de exemplo a cada 5 min).

## Deploy (Dokploy)

- Cadastre as variáveis do `.env.example` no painel Environment do Dokploy, com segredos fortes.
- Rotas no Traefik: `radar.gooses.cc` path `/` para `frontend:80`; path `/api` para `backend:5000`, com Strip Path desabilitado.
- Nunca use prefixo `VITE_` para segredos: essas variáveis vão para o bundle público.
