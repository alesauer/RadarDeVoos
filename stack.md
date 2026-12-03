# stack.md --- Radar de Passagens

**Projeto:** Radar de Passagens\
**Domínio de produção:** `https://radar.gooses.cc`\
**Infraestrutura:** VPS Linux na Hostinger, Docker Compose e Dokploy\
**Objetivo deste documento:** definir a stack tecnológica, a arquitetura
de execução, os serviços de infraestrutura e as convenções técnicas do
SaaS.

------------------------------------------------------------------------

## 1. Diretrizes gerais

-   Arquitetura baseada em Docker Compose, com serviços independentes
    para frontend, backend, worker, agendador, Redis e PostgreSQL.
-   Aplicação mobile-first, responsiva e instalável como PWA.
-   Separação entre API HTTP e processamento assíncrono.
-   Persistência de dados em PostgreSQL com volume Docker.
-   Configurações e credenciais exclusivamente por variáveis de
    ambiente.
-   Deploy automatizado pelo Dokploy a partir do repositório Git.
-   Comunicação interna entre containers por rede Docker privada.
-   Nenhuma porta do PostgreSQL ou Redis deve ser publicada na internet.
-   Código compartilhado entre API e processos de background, evitando
    duplicação de regras de negócio.

## 2. Stack tecnológica

### 2.1 Infraestrutura e deploy

  Camada            Tecnologia                               Responsabilidade
  ----------------- ---------------------------------------- -------------------------------------
  Servidor          VPS Linux Hostinger                      Hospedagem da aplicação
  Containers        Docker                                   Empacotamento e isolamento
  Orquestração      Docker Compose                           Execução dos serviços
  Deploy            Dokploy                                  Build, deploy, variáveis e domínios
  Proxy reverso     Traefik do Dokploy                       Roteamento HTTPS
  DNS               Cloudflare                               Resolução do domínio
  Certificado TLS   Let's Encrypt, gerenciado pelo Dokploy   HTTPS

Domínio principal: `radar.gooses.cc`.

### 2.2 Frontend

  Tecnologia   Uso
  ------------ ------------------------------------------
  React        Biblioteca de interface
  Vite         Build e desenvolvimento
  TypeScript   Tipagem estática recomendada
  PWA          Instalação e experiência mobile
  HTML/CSS     Estrutura e apresentação
  Nginx        Servir os arquivos estáticos em produção

Diretrizes: - Mobile-first em todas as telas e componentes. - Layout
responsivo para celular, tablet e desktop. - Comunicação com o backend
exclusivamente por API REST. - Utilizar URL relativa `/api` para
chamadas à API em produção. - Não armazenar segredos de backend no
bundle do frontend. - Configurar manifest, ícones e service worker da
PWA. - Tratar estados de carregamento, erro, ausência de resultados e
perda de conexão.

### 2.3 Backend

  Tecnologia                Uso
  ------------------------- -------------------------------
  Python                    Linguagem principal
  Flask                     Framework HTTP
  Flask Blueprint           Organização modular das rotas
  Flask-CORS                Política de CORS
  Flask-JWT-Extended        Autenticação JWT
  SQLAlchemy                ORM e persistência
  Flask-Migrate / Alembic   Migrações do banco
  Gunicorn                  Servidor WSGI de produção

Diretrizes: - API REST versionada, preferencialmente sob `/api/v1`. -
Organização por módulos/Blueprints. - Validação de entrada e respostas
de erro padronizadas. - Autorização e isolamento dos dados por
usuário. - Configuração por variáveis de ambiente. - O processo HTTP não
deve executar buscas demoradas de voos diretamente; deve delegar essas
operações à fila. - Implementar endpoints de saúde, por exemplo
`/api/health`.

### 2.4 Processamento assíncrono

  -----------------------------------------------------------------------
  Tecnologia                          Uso
  ----------------------------------- -----------------------------------
  Celery                              Execução de tarefas em background

  Redis                               Broker de mensagens e backend de
                                      resultados, quando necessário

  Celery Beat                         Agendamento periódico de tarefas

  Python                              Código das tarefas e regras de
                                      negócio
  -----------------------------------------------------------------------

O sistema terá dois processos distintos, executados a partir da mesma
imagem/código do backend:

**Worker** - Consome tarefas da fila. - Consulta a API de voos da
Ignav. - Processa resultados e atualiza preços. - Compara preços
encontrados com referências de preço médio. - Processa múltiplos radares
e suas configurações. - Solicita o envio de notificações. - Executa
retentativas controladas em falhas temporárias.

**Scheduler (Celery Beat)** - Publica tarefas periódicas na fila do
Redis. - Identifica radares ativos que devem ser processados. - Respeita
frequência, intervalos e datas configurados. - Não executa as buscas
diretamente: apenas agenda e publica tarefas.

**Importante:** manter o Celery Beat em serviço/container separado do
Worker. Isso evita que a inicialização de múltiplos workers provoque
agendamentos duplicados e permite escalar o consumo da fila
independentemente do agendamento.

Diretrizes para tarefas: - Definir timeouts para chamadas externas. -
Configurar número máximo de tentativas e backoff exponencial. - Evitar
tarefas duplicadas por meio de idempotência e controle de execução. -
Respeitar limites e políticas de uso da API externa. - Registrar logs e
estados de execução. - Evitar concorrência indevida para o mesmo
radar. - Não considerar uma tarefa concluída antes de persistir os
resultados relevantes.

### 2.5 Banco de dados

  Tecnologia                Uso
  ------------------------- ------------------------------
  PostgreSQL                Banco relacional
  SQLAlchemy                Mapeamento objeto-relacional
  Alembic / Flask-Migrate   Controle de versão do schema

Diretrizes: - PostgreSQL em container próprio. - Volume Docker
persistente. - Sem exposição de porta pública. - Backup periódico e
procedimento de restauração documentado. - Migrações executadas de forma
controlada durante o deploy. - Índices adequados para consultas por
usuário, radar, rota e data.

### 2.6 Integrações externas

  Serviço               Tecnologia      Finalidade
  --------------------- --------------- ---------------------------
  Busca de voos         Ignav           Consulta de voos e preços
  E-mail                Resend          Notificações por e-mail
  WhatsApp              Evolution API   Notificações por WhatsApp
  Autenticação social   Google OAuth    Login com conta Google

Todas as credenciais e URLs de integração devem ser configuradas por
variáveis de ambiente no Dokploy. Não inserir chaves em código-fonte,
arquivos versionados ou variáveis `VITE_*`.

------------------------------------------------------------------------

## 3. Arquitetura de execução

``` text
                         INTERNET
                            |
                    radar.gooses.cc
                            |
                    CLOUDFLARE DNS
                            |
                    DOKPLOY / TRAEFIK
                            |
                 +----------+----------+
                 |                     |
             FRONTEND                BACKEND
             React/Vite              Flask API
             Nginx                   Gunicorn
                 |                     |
                 |                +----+----------------+
                 |                |                     |
                 |              REDIS               POSTGRES
                 |                |                     |
                 |                |                 Volume persistente
                 |          +-----+------+
                 |          |            |
                 |        WORKER       BEAT
                 |          |
                 |     +----+-----+
                 |     |          |
                 |   IGNAV    NOTIFICAÇÕES
                 |              /       \
                 |          RESEND   EVOLUTION
                 |
                 +------ HTTPS / API
```

### Serviços do Docker Compose

A implantação terá seis serviços:

  -----------------------------------------------------------------------
  Serviço           Imagem/build      Processo          Exposição
  ----------------- ----------------- ----------------- -----------------
  `frontend`        Build do frontend Nginx             Roteado pelo
                                                        Traefik

  `backend`         Build do backend  Gunicorn + Flask  Roteado pelo
                                                        Traefik em `/api`

  `worker`          Mesma imagem do   Celery worker     Apenas rede
                    backend                             interna

  `scheduler`       Mesma imagem do   Celery Beat       Apenas rede
                    backend                             interna

  `redis`           Imagem oficial    Broker Celery     Apenas rede
                    Redis                               interna

  `database`        Imagem oficial    Banco de dados    Apenas rede
                    PostgreSQL                          interna
  -----------------------------------------------------------------------

Worker e Scheduler não precisam de Dockerfiles independentes: podem
reutilizar a imagem do backend, alterando somente o comando de
inicialização.

------------------------------------------------------------------------

## 4. Organização sugerida do repositório

``` text
radar-passagens/
│
├── frontend/
│   ├── src/
│   ├── public/
│   ├── Dockerfile
│   ├── nginx.conf
│   └── package.json
│
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── config/
│   │   ├── models/
│   │   ├── routes/
│   │   ├── services/
│   │   ├── tasks/
│   │   ├── integrations/
│   │   └── extensions.py
│   ├── migrations/
│   ├── tests/
│   ├── Dockerfile
│   └── requirements.txt
│
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

A estrutura pode evoluir, mas deve manter separação clara entre rotas
HTTP, regras de negócio, integrações externas e tarefas assíncronas.

------------------------------------------------------------------------

## 5. Comunicação e roteamento

Domínio de produção: `radar.gooses.cc`.

  Caminho                                Destino
  -------------------------------------- ------------------------
  `https://radar.gooses.cc/`             Frontend / Nginx
  `https://radar.gooses.cc/api`          Backend / Flask
  `https://radar.gooses.cc/api/health`   Healthcheck do backend

Configuração no Dokploy: - Regra do frontend: host `radar.gooses.cc`,
path `/`, porta do container `80`. - Regra do backend: host
`radar.gooses.cc`, path `/api`, porta do container `5000`. - HTTPS
habilitado nas duas regras. - Não remover o prefixo `/api` no proxy
(Strip Path desabilitado), pois o backend recebe as rotas com esse
prefixo. - Frontend utiliza `VITE_API_URL=/api`.

O backend deve escutar em `0.0.0.0:5000` dentro do container. O frontend
deve servir os arquivos estáticos na porta `80`.

------------------------------------------------------------------------

## 6. Variáveis de ambiente

As variáveis abaixo são uma referência inicial. O `.env.example` deve
conter apenas nomes e valores ilustrativos, nunca credenciais reais.

``` env
# Aplicação
APP_ENV=production
APP_URL=https://radar.gooses.cc
SECRET_KEY=
JWT_SECRET_KEY=

# PostgreSQL
POSTGRES_DB=radar
POSTGRES_USER=radar
POSTGRES_PASSWORD=
DATABASE_URL=postgresql://radar:${POSTGRES_PASSWORD}@database:5432/radar

# Redis / Celery
REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=redis://redis:6379/1
CELERY_RESULT_BACKEND=redis://redis:6379/2

# E-mail - Resend
RESEND_API_KEY=

# WhatsApp - Evolution
EVOLUTION_API_URL=
EVOLUTION_API_KEY=
EVOLUTION_INSTANCE=

# Busca de voos - Ignav
IGNAV_API_BASE_URL=https://ignav.com/api
IGNAV_API_KEY=
IGNAV_MARKET=BR
IGNAV_TIMEOUT_SECONDS=20

# Google OAuth
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
GOOGLE_REDIRECT_URI=https://radar.gooses.cc/api/auth/google/callback
```

Observações: - Ajustar nomes e parâmetros às exigências reais de cada
integração. - Se a aplicação usar uma URL de banco montada por
variáveis, garantir que a senha tenha tratamento correto para caracteres
especiais; alternativamente, construir a URL com
`SQLAlchemy URL.create`. - O `DATABASE_URL` pode ser montado na
configuração da aplicação a partir das variáveis `POSTGRES_*`, evitando
duplicidade de configuração. - Segredos devem ser fortes, exclusivos por
ambiente e cadastrados no painel Environment do Dokploy. - Não usar
prefixo `VITE_` em chaves privadas. Variáveis `VITE_*` são incorporadas
ao bundle do frontend e ficam públicas.

------------------------------------------------------------------------

## 7. Persistência e volumes

Volumes persistentes obrigatórios: - PostgreSQL: dados do banco. -
Redis: persistência não é obrigatória para a fila se as tarefas puderem
ser reconstruídas; avaliar AOF conforme a política de recuperação
adotada.

A aplicação não deve depender do filesystem efêmero dos containers para
armazenar dados importantes. Backups do PostgreSQL devem ser armazenados
fora do volume principal, preferencialmente em destino externo.

------------------------------------------------------------------------

## 8. Segurança

-   PostgreSQL e Redis sem portas publicadas externamente.
-   HTTPS obrigatório em produção.
-   Segredos exclusivamente em variáveis de ambiente protegidas no
    Dokploy.
-   JWT com expiração e política de renovação.
-   Validação de permissões em todas as operações por usuário.
-   CORS restrito aos domínios autorizados.
-   Proteção contra abuso e excesso de requisições na API.
-   Logs sem tokens, senhas ou dados sensíveis.
-   Dependências atualizadas e imagens oficiais/minimizadas.
-   Google OAuth com redirect URI exata do ambiente.
-   Limites de chamadas e tratamento seguro de erros nas integrações
    externas.

------------------------------------------------------------------------

## 9. Observabilidade e operação

-   Logs de aplicação enviados para stdout/stderr, acessíveis pelo
    Dokploy.
-   Healthcheck do backend e do PostgreSQL.
-   Monitorar reinicializações, consumo de CPU/memória e tamanho das
    filas.
-   Registrar falhas e duração das tarefas Celery.
-   Criar política de retenção para resultados e logs.
-   Documentar backup, restauração e procedimento de rollback.

------------------------------------------------------------------------

## 10. Diretrizes de escalabilidade

A arquitetura permite escalar os processos independentemente: - Mais
réplicas de Worker para aumentar a capacidade de processamento. -
Backend escalado separadamente conforme o tráfego HTTP. - Scheduler
mantido como instância única, salvo adoção de mecanismo explícito de
liderança/lock. - Redis e PostgreSQL dimensionados conforme volume de
radares, consultas e histórico.

Aumentar a quantidade de workers não deve aumentar a frequência de
agendamento. O Scheduler deve permanecer único para evitar publicação
duplicada de tarefas.

------------------------------------------------------------------------

## 11. Decisões tecnológicas consolidadas

  Decisão                    Definição
  -------------------------- ---------------------------------
  Infraestrutura             Docker + Docker Compose
  Deploy                     Dokploy em VPS Hostinger
  Frontend                   React + Vite + PWA
  Servidor frontend          Nginx
  Backend                    Python + Flask
  Organização API            Flask Blueprints
  Servidor WSGI              Gunicorn
  Autenticação               JWT + Google OAuth
  ORM                        SQLAlchemy
  Migrações                  Flask-Migrate / Alembic
  Banco                      PostgreSQL
  Processamento assíncrono   Celery
  Broker                     Redis
  Agendamento                Celery Beat em serviço separado
  Busca de voos              Ignav
  E-mail                     Resend
  WhatsApp                   Evolution API
  Domínio                    radar.gooses.cc

**Este documento define a stack tecnológica.** Requisitos funcionais,
regras de negócio, contratos detalhados das APIs externas, UX/UI, testes
e critérios de aceite devem permanecer em documentos próprios
(`requisitos.md`, `apis.md`, `ux.md`, entre outros).
