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

## Integração Ignav (busca de voos)

Código em `backend/app/integrations/ignav/`:

- `client.py`: HTTP com `X-Api-Key`, timeout, logs sem segredos e erros tipados (`IgnavAuthError`, `IgnavQuotaError`, `IgnavRateLimitError`, `IgnavTimeoutError`...).
- `schemas.py`: contrato interno normalizado (preço com moeda e `verified`, etapas, segmentos com horário local/UTC/fuso, `ignav_id`).
- `service.py`: valida os critérios e expõe `search_airports`, `search_one_way`, `search_round_trip`, `search_legs` e `get_booking_links` (404 vira "sem links").

```python
from app.integrations.ignav import get_ignav_service

result = get_ignav_service().search_round_trip("GRU", "LIS", "2027-03-10", "2027-03-24", adults=2)
result.to_dict()
```

Variáveis: `IGNAV_API_BASE_URL`, `IGNAV_API_KEY`, `IGNAV_MARKET` (padrão `BR`), `IGNAV_TIMEOUT_SECONDS` (padrão 20).
Sem `IGNAV_API_KEY` o app sobe normalmente; as chamadas levantam `IgnavNotConfiguredError` sem tocar na API, e `/api/health/ready` mostra `"ignav": "disabled"`.

## Login e radares

- **Login Google:** o frontend usa o Google Identity Services para obter um ID Token e o envia a
  `POST /api/v1/auth/google`. O backend valida o token (assinatura, emissor, audiência, validade e
  e-mail verificado), cria ou localiza o usuário pelo `sub` do Google e devolve JWTs próprios
  (access de 60 min e refresh de 30 dias). Sem `GOOGLE_CLIENT_ID` o app sobe e a tela de login
  avisa que o Google não está configurado.
- **Configurar no Google Cloud:** APIs e serviços → Credenciais → Criar ID do cliente OAuth →
  "Aplicativo da Web". Em "Origens JavaScript autorizadas", inclua `https://radar.gooses.cc` (e
  `http://localhost:8080` / `http://localhost:5173` para desenvolvimento). Não é preciso URI de
  redirecionamento nem client secret.
- **Radares:** `GET/POST /api/v1/radars`, `GET/PATCH/DELETE /api/v1/radars/<id>`,
  `POST /api/v1/radars/<id>/pause|activate` e `GET /api/v1/radars/limits`. Cada usuário só vê os
  próprios radares. Limites do MVP (variáveis `RADAR_*`): 3 radares ativos, frequência 6/12/24h
  (padrão 12h) e no máximo 7 combinações de datas por radar.
- **Aeroportos:** `GET /api/v1/airports?q=` faz o autocomplete pela Ignav; sem `IGNAV_API_KEY` o
  formulário aceita o código IATA digitado.

## Deploy (Dokploy)

- Cadastre as variáveis do `.env.example` no painel Environment do Dokploy, com segredos fortes.
- Rotas no Traefik: `radar.gooses.cc` path `/` para `frontend:80`; path `/api` para `backend:5000`, com Strip Path desabilitado.
- Nunca use prefixo `VITE_` para segredos: essas variáveis vão para o bundle público.
