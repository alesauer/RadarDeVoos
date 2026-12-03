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
- A agenda fica em `beat_schedule` em `backend/app/celery_app.py`: `dispatch-due-radars` a cada minuto,
  `purge-old-data` diariamente às 03:30, `alert-admins` a cada 5 min e um `heartbeat` a cada 5 min.

## Monitoramento e avisos

1. A cada minuto o Beat chama `dispatch_due_radars`, que reserva os radares ativos com `next_run_at`
   vencido (empurrando o próximo horário pela frequência do radar: 6, 12 ou 24h) e enfileira `run_radar`.
   Sem `IGNAV_API_KEY` nada é consultado e os radares ficam aguardando.
2. `run_radar` consulta até 7 combinações de datas na Ignav (`market=BR`), com cache de 1h para consultas
   idênticas entre usuários, e grava o menor preço em BRL de cada combinação (`price_observations`) e o
   resumo diário (`price_daily_summaries`).
3. Oferta aderente: preço total <= preço máximo **ou** desconto >= % do radar sobre a média confiável
   (10 observações em 7 dias distintos, janela de 60 dias, mesma rota/tipo/cabine/passageiros/mala/faixa de
   antecedência). Categorias RN011: Excelente >= 30%, Ótima >= 20%, Boa >= 10%, Regular >= 0%.
4. A mesma oferta (rota, datas, passageiros, voos, tarifa) só é avisada de novo se cair 5% ou subir de
   categoria. Cada execução gera no máximo uma mensagem por canal com as 3 melhores ofertas; o link de compra
   é pedido à Ignav só nesse momento (sem link, o aviso sai com "link indisponível").
5. `send_notification` envia por e-mail (Resend, com `Idempotency-Key`) e WhatsApp (Evolution API v2,
   `POST /message/sendText/{instância}`), com até 4 tentativas (2, 4 e 8 min). Um canal não bloqueia o outro.
6. Teto mensal de gasto com a Ignav (`IGNAV_MONTHLY_BUDGET_USD`, padrão US$ 30, alerta no log em 80%):
   ao atingir, as execuções são adiadas até o mês seguinte.
7. Retenção (`purge-old-data`, 03:30, valores em `RETENTION_*`): observações 90 dias, resumo diário 2 anos,
   avisos 12 meses, execuções e eventos 30 dias (execuções do mês corrente nunca saem, pois somam o consumo
   da Ignav), oportunidades não vistas há 90 dias. Ao excluir a conta (`DELETE /api/v1/me` com
   `{"confirm": "EXCLUIR"}`), dados pessoais, radares e avisos são apagados e o histórico de preços fica anonimizado.

## Histórico de preços

Cada radar tem um gráfico em "Preços e ofertas": menor preço por dia (fuso `APP_TIMEZONE`), média de
referência, seu preço máximo, preço atual, mais barato e tendência (últimos 7 dias contra os 7 anteriores).
Períodos de 7 dias a 1 ano. Os preços do próprio radar ficam 90 dias; quando o radar tem poucos dados,
o gráfico usa o resumo diário da rota (mesmos passageiros, cabine e mala), guardado por 2 anos.
API: `GET /api/v1/radars/<id>/history?days=7|30|90|180|365`.

## Backup do banco

O serviço `backup` (pasta `backup/`, imagem `postgres:16-alpine`) faz um `pg_dump -Fc` por dia às
`BACKUP_HOUR` (padrão 4h, fuso `APP_TIMEZONE`) e um na subida se não houver backup das últimas 24h. Cada arquivo
é conferido com `pg_restore -l` e guardado no volume `backups` por `BACKUP_KEEP_DAYS` (padrão 14).
Com `BACKUP_S3_BUCKET` (+ chaves e, para R2/B2/MinIO, `BACKUP_S3_ENDPOINT`) cada arquivo também vai para o S3.
Sucesso e falha aparecem na tela Saúde do sistema; sem backup há `BACKUP_MAX_AGE_HOURS` (30h), o administrador é alertado.

- Backup manual: `docker compose exec backup backup.sh now` (no Dokploy: terminal do serviço `backup`, `backup.sh now`).
- Listar: `docker compose exec backup ls -lh /backups`.
- Restaurar (apaga e recria os objetos do banco atual):
  `docker compose exec backup sh -c 'PGPASSWORD=$POSTGRES_PASSWORD pg_restore -h database -U $POSTGRES_USER -d $POSTGRES_DB --clean --if-exists --no-owner /backups/radar-AAAAMMDD-HHMMSS.dump'`

## Monitoramento de erros

Sem serviço externo: falhas viram eventos na tabela `system_events` (30 dias) e aparecem em **Saúde do
sistema** (`/admin`, só administradores): consultas à Ignav que falharam (total ou parcial), avisos não
entregues, exceções nas tarefas do worker, erros 500 da API, backups e limpezas. A tela também mostra
radares atrasados (worker/agendador parado), o sinal de vida do worker e as integrações configuradas.
A cada 5 min, os erros novos viram **um** alerta por e-mail/WhatsApp para os administradores que deixaram
"Alertas de falhas" ligado no perfil (padrão: ligado), no máximo um a cada `ADMIN_ALERT_INTERVAL_MINUTES` (60).
O botão "Enviar alerta de teste" confere os canais. Opcional: `SENTRY_DSN` liga o Sentry no backend.
API: `GET /api/v1/admin/health`, `GET /api/v1/admin/events?level=&source=`, `POST /api/v1/admin/alerts/test`.

## App no celular (PWA)

Instalável (manifest, ícones, service worker com atualização automática). No Android/Chrome aparece o
botão "Instalar"; no iPhone, a instrução "Compartilhar > Adicionar à Tela de Início". No celular há uma
barra de navegação inferior, aviso de "sem internet" e a lista de radares se atualiza ao voltar para o app.

Na tela: cada radar mostra o resultado da última consulta, "Ver ofertas" e "Buscar agora" (antecipa a
consulta, no máximo uma a cada 10 min). Em **Avisos** o usuário escolhe e-mail/WhatsApp, cadastra o número
e envia mensagens de teste.

**Perfil** (`/perfil`): nome, e-mail, canais de aviso e teste. Administradores (`ADMIN_EMAILS` ou `users.is_admin`)
veem o consumo da Ignav no mês (consultas, cache, falhas, gasto, previsão e gráfico diário) e podem marcar
"me avisar" para receber, uma vez por mês, um aviso ao passar de `IGNAV_BUDGET_ALERT_PERCENT` e outro ao atingir o teto.

API: `GET /api/v1/radars/<id>/activity`, `POST /api/v1/radars/<id>/run`,
`GET|PATCH /api/v1/me/preferences`, `GET /api/v1/me/usage` (admin), `POST /api/v1/me/notifications/test`, `GET /api/v1/me/notifications`.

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
