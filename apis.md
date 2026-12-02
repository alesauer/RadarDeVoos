# APIs e Integrações — SaaS de Busca de Passagens Aéreas

> Documento técnico de referência para implementação das integrações externas. Deve ser utilizado em conjunto com `stack.md` e `ux.md`.
>
> **Escopo:** definir provedores, responsabilidades, fluxos de comunicação, segurança, configuração por ambiente e variáveis de ambiente. Este documento não define requisitos funcionais completos nem telas.

## 1. Diretrizes gerais

- O backend Flask será o único componente autorizado a consumir APIs privadas e armazenar credenciais de provedores.
- O frontend React/Vite nunca deverá receber chaves privadas, tokens administrativos ou segredos de integração.
- Todas as integrações externas deverão ser encapsuladas em módulos/serviços próprios no backend, evitando chamadas diretas espalhadas pelas rotas e regras de negócio.
- Toda comunicação deverá utilizar HTTPS.
- Credenciais e configurações sensíveis serão lidas exclusivamente de variáveis de ambiente (`.env` em desenvolvimento e variáveis do ambiente no Dokploy em produção).
- O arquivo `.env` não será versionado. O repositório deverá conter apenas `.env.example`, com nomes e valores fictícios/vazios.
- O backend deverá validar entradas, tratar erros externos, registrar logs sem segredos e aplicar timeouts nas chamadas HTTP.
- As integrações deverão ser substituíveis sem exigir alterações nas telas ou nas regras centrais do sistema.

## 2. Visão geral das integrações

| Integração | Finalidade | Consumidor | Autenticação |
|---|---|---|---|
| Resend | Envio de e-mails transacionais | Backend Flask | API Key |
| Evolution API | Envio e recebimento de mensagens WhatsApp | Backend Flask ↔ Evolution | API Key da instância/servidor |
| Ignav | Pesquisa de tarifas e obtenção de links de compra | Backend Flask | API Key no header `X-Api-Key` |
| Google Identity | Login/cadastro com conta Google | Frontend + Backend Flask | OAuth 2.0 / OpenID Connect; validação do ID Token |

## 3. Resend — envio de e-mails

**Provedor:** [Resend](https://resend.com/)

### Responsabilidade

Centralizar o envio de e-mails transacionais da aplicação, como confirmação de cadastro, autenticação/recuperação de acesso, avisos e notificações relacionadas às funcionalidades que forem definidas posteriormente.

### Arquitetura

1. O módulo de negócio solicita o envio ao serviço interno de e-mail.
2. O serviço interno monta o conteúdo usando templates versionados no projeto.
3. O backend chama a API Resend usando a chave privada armazenada no ambiente.
4. O backend registra o resultado do envio (identificador do provedor, status e data), sem armazenar credenciais.

### Regras técnicas

- A integração será feita pelo backend Python, usando cliente HTTP ou SDK oficial compatível.
- Definir remetente verificado por domínio, por exemplo `Nome do Produto <nao-responda@SEU_DOMINIO>`.
- Não utilizar endereço de teste do provedor em produção.
- Templates devem ficar separados da lógica de negócio.
- Tratar falhas temporárias com retentativas controladas; evitar duplicidade de mensagens em retentativas.
- Webhooks de eventos do Resend poderão ser adicionados para acompanhar entrega, rejeição, bounce e reclamações. Validar a assinatura do webhook antes de aceitar eventos.

### Variáveis de ambiente

- `RESEND_API_KEY`: chave privada da API.
- `RESEND_FROM_EMAIL`: remetente verificado utilizado pela aplicação.
- `RESEND_WEBHOOK_SECRET`: segredo de validação do webhook, caso o webhook seja habilitado.

## 4. Evolution API — integração WhatsApp

**Provedor:** [Evolution API](https://github.com/EvolutionAPI/evolution-api)

### Responsabilidade

Integrar o sistema ao WhatsApp por meio da instância configurada na Evolution API, permitindo notificações e comunicações automatizadas previstas pelo produto.

### Arquitetura

- O backend Flask inicia todas as mensagens por meio de um serviço interno de WhatsApp.
- O backend comunica-se com a URL da Evolution API configurada no ambiente.
- Eventos recebidos da Evolution chegam a um endpoint de webhook do backend.
- O endpoint valida a origem/segredo configurado, valida o formato do evento e processa apenas eventos conhecidos.
- O frontend não deve chamar a Evolution diretamente.

### Regras técnicas e operacionais

- Manter URL base, chave de API e nome da instância configuráveis por ambiente.
- Não assumir que o nome da instância será igual em desenvolvimento e produção.
- Validar e normalizar números para o padrão internacional E.164 antes do envio, considerando a convenção exigida pela Evolution.
- Tratar estados de conexão, desconexão, falha de envio e indisponibilidade do serviço.
- Implementar idempotência no processamento de webhooks para evitar mensagens ou ações duplicadas.
- Não registrar tokens, QR Codes, conteúdo sensível ou dados pessoais desnecessários nos logs.
- Respeitar consentimento do usuário, preferências de comunicação e regras aplicáveis ao uso do WhatsApp. Não enviar mensagens não solicitadas.
- A configuração e a manutenção da sessão/instância WhatsApp são responsabilidades operacionais da Evolution, não do frontend.

### Variáveis de ambiente

- `EVOLUTION_API_URL`: URL base acessível pelo backend (preferir comunicação pela rede privada Docker quando disponível).
- `EVOLUTION_API_KEY`: chave de autenticação exigida pela instalação.
- `EVOLUTION_INSTANCE`: nome da instância WhatsApp utilizada.
- `EVOLUTION_WEBHOOK_SECRET`: segredo compartilhado para validar chamadas recebidas, se suportado/configurado na instalação.

> A Evolution possui variações entre versões e configurações. Confirmar os endpoints e o mecanismo de autenticação da versão efetivamente instalada antes da implementação. Não fixar endpoints administrativos ou nomes de headers sem validar a documentação da versão em uso.

## 5. Ignav — pesquisa de voos

**Provedor:** [Ignav](https://ignav.com/) · [Documentação da API](https://ignav.com/docs)

### Responsabilidade

Fornecer dados de tarifas e itinerários aéreos e, quando solicitado, links externos para que o usuário prossiga com a compra junto à companhia aérea ou agência indicada.

A Ignav é uma API de pesquisa e links de reserva. A aplicação não deve tratar a resposta como emissão de bilhete, reserva confirmada ou garantia de preço/disponibilidade.

### Base URL e autenticação

- Base URL: `https://ignav.com/api`
- Autenticação: header `X-Api-Key: <IGNAV_API_KEY>`.
- A chave deverá permanecer exclusivamente no backend.

### Endpoints de referência

| Operação | Método e endpoint | Uso |
|---|---|---|
| Buscar aeroportos | `GET /airports` | Resolver texto/cidade para códigos IATA |
| Buscar voos só ida | `POST /fares/one-way` | Consultar tarifas de ida |
| Buscar ida e volta | `POST /fares/round-trip` | Consultar tarifas de ida e volta |
| Busca flexível | `POST /fares/search` | Consultas com uma ou duas etapas ordenadas, incluindo multi-city/open-jaw conforme suporte da API |
| Links de compra | `POST /fares/booking-links` | Obter links para um itinerário selecionado |

### Fluxo de integração

1. O frontend envia os critérios de pesquisa ao backend.
2. O backend valida os parâmetros (origem, destino, datas, passageiros, cabine e filtros suportados).
3. O serviço Ignav converte os critérios para o formato esperado pela API e faz a requisição autenticada.
4. O backend normaliza a resposta para um contrato interno estável, sem expor a chave da API.
5. Cada itinerário retornado deve preservar o `ignav_id`, necessário para solicitar os links de compra posteriormente.
6. Quando o usuário selecionar um itinerário e solicitar opções de compra, o backend envia o `ignav_id` para `POST /fares/booking-links`.
7. O frontend apresenta os links recebidos como links externos, deixando claro que a finalização ocorrerá no site do fornecedor.

### Regras importantes

- Não chamar a Ignav diretamente do navegador.
- Não construir URLs de compra manualmente quando a API disponibilizar links para o `ignav_id` do itinerário.
- O `ignav_id` deve ser associado à pesquisa/itinerário correspondente e não deve ser confundido com identificador interno do sistema.
- Preço, moeda, horário local, fuso horário, duração, escalas, companhia e segmentos devem ser preservados na normalização.
- Exibir a moeda retornada e não presumir que todos os resultados estarão em BRL. Configurar `market` conforme o mercado atendido (por exemplo, `BR`) quando aplicável.
- Distinguir preços verificados de valores não verificados. Não apresentar valor não verificado como tarifa confirmada.
- Informar que tarifas e disponibilidade podem mudar até a conclusão da compra no site externo.
- Tratar `404` na consulta de links como ausência de link disponível para aquele itinerário, sem derrubar a pesquisa inteira.
- Implementar timeout, tratamento de erros HTTP e logs de consumo. Evitar repetição automática de pesquisas pagas sem critério.
- Considerar cache de curta duração para pesquisas idênticas, respeitando as condições do provedor e evitando apresentar dados antigos como atuais.

### Variáveis de ambiente

- `IGNAV_API_BASE_URL=https://ignav.com/api`
- `IGNAV_API_KEY`: chave privada fornecida pela Ignav.
- `IGNAV_MARKET=BR`: mercado padrão, ajustável por ambiente/configuração.
- `IGNAV_TIMEOUT_SECONDS`: timeout das requisições.

## 6. Google — autenticação social

**Provedor:** [Google Identity](https://developers.google.com/identity)

### Responsabilidade

Permitir que o usuário entre ou crie uma conta usando sua conta Google. A autenticação Google será utilizada para comprovar a identidade; a sessão da aplicação continuará sendo administrada pelo backend próprio, conforme a stack definida em `stack.md` (Flask + JWT).

### Fluxo recomendado

1. O frontend React inicia o fluxo Google Identity Services usando o `GOOGLE_CLIENT_ID`.
2. Após autenticação, o Google retorna um ID Token.
3. O frontend envia o ID Token ao backend por HTTPS.
4. O backend valida criptograficamente o token usando biblioteca oficial/confiável, verificando assinatura, emissor (`iss`), audiência (`aud`), validade (`exp`) e demais claims necessários.
5. O backend identifica a conta pelo identificador estável `sub` do Google; e-mail não deve ser usado isoladamente como identificador primário.
6. O backend cria ou localiza o usuário local e emite os JWTs próprios da aplicação.
7. As próximas chamadas autenticadas utilizam os JWTs da aplicação, não o ID Token do Google.

### Regras de segurança

- Nunca confiar em nome, e-mail ou ID de usuário enviados livremente pelo frontend sem validação do ID Token.
- Não aceitar ID Token destinado a outro `client_id`.
- Não armazenar senha Google nem solicitar credenciais Google diretamente.
- Definir política de associação de contas quando um e-mail Google coincidir com uma conta local existente; não vincular contas automaticamente sem validação segura.
- Definir estratégia de expiração, renovação e revogação dos JWTs próprios conforme o módulo de autenticação da aplicação.
- O `GOOGLE_CLIENT_SECRET`, se o fluxo/configuração adotado exigir seu uso, ficará somente no backend. Para o fluxo de autenticação com ID Token no navegador, o `GOOGLE_CLIENT_ID` é público e pode ser usado no frontend.
- Configurar origens JavaScript autorizadas e URIs de redirecionamento no Google Cloud Console conforme os domínios de desenvolvimento e produção.

### Variáveis de ambiente

- `GOOGLE_CLIENT_ID`: identificador OAuth do projeto Google.
- `GOOGLE_CLIENT_SECRET`: segredo OAuth, somente se necessário ao fluxo escolhido; nunca expor no frontend.
- `GOOGLE_REDIRECT_URI`: URI de retorno, quando o fluxo utilizar redirecionamento no backend.

## 7. Organização sugerida no backend

Manter as integrações isoladas em serviços/adaptadores. A estrutura abaixo é uma orientação, a ser conciliada com a organização final do `stack.md`:

```text
backend/
├── app/
│   ├── integrations/
│   │   ├── resend/
│   │   │   ├── client.py
│   │   │   └── service.py
│   │   ├── evolution/
│   │   │   ├── client.py
│   │   │   └── service.py
│   │   ├── ignav/
│   │   │   ├── client.py
│   │   │   ├── schemas.py
│   │   │   └── service.py
│   │   └── google/
│   │       ├── token_verifier.py
│   │       └── service.py
│   ├── config.py
│   └── ...
└── .env
```

- `client.py`: comunicação HTTP/SDK com o provedor, autenticação, timeout e tratamento técnico.
- `service.py`: adaptação da integração para os serviços e modelos internos da aplicação.
- `schemas.py`: validação/normalização dos dados externos quando necessário.
- As rotas Flask/Blueprint devem chamar os serviços internos, nunca implementar diretamente a comunicação com provedores.

## 8. Gestão de variáveis de ambiente

### Regra obrigatória

Todas as chaves, tokens, URLs privadas, identificadores de cliente e configurações variáveis por ambiente deverão estar em variáveis de ambiente. O mesmo conjunto de nomes será utilizado localmente e no Dokploy.

### `.env.example`

O repositório deverá manter um arquivo de exemplo semelhante ao abaixo. Os valores são placeholders e não são credenciais reais:

```dotenv
# Aplicação
APP_ENV=development
APP_SECRET_KEY=CHANGE_ME

# Resend — e-mail
RESEND_API_KEY=
RESEND_FROM_EMAIL=
RESEND_WEBHOOK_SECRET=

# Evolution API — WhatsApp
EVOLUTION_API_URL=
EVOLUTION_API_KEY=
EVOLUTION_INSTANCE=
EVOLUTION_WEBHOOK_SECRET=

# Ignav — busca de voos
IGNAV_API_BASE_URL=https://ignav.com/api
IGNAV_API_KEY=
IGNAV_MARKET=BR
IGNAV_TIMEOUT_SECONDS=20

# Google Identity — login social
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
GOOGLE_REDIRECT_URI=
```

### Regras para Docker Compose e Dokploy

- O backend deverá receber as variáveis por `environment` ou `env_file`, sem copiar o arquivo `.env` para dentro da imagem.
- O `.env` local deverá ser ignorado pelo Git (`.gitignore`).
- No Dokploy, cadastrar as mesmas variáveis na configuração de ambiente do serviço/container do backend.
- Não é necessário disponibilizar segredos para os containers frontend ou banco de dados, salvo variáveis específicas e não secretas que esses serviços realmente utilizem.
- O frontend poderá receber apenas variáveis públicas necessárias ao build, como `VITE_GOOGLE_CLIENT_ID`. Essa variável é identificador público, não segredo. Nenhuma outra chave privada deverá usar prefixo `VITE_`.
- Se for utilizado `VITE_GOOGLE_CLIENT_ID`, manter seu valor sincronizado com `GOOGLE_CLIENT_ID` no ambiente de build.
- Alterações nas variáveis do Dokploy devem provocar redeploy/recriação do serviço para que o processo receba os novos valores.
- Nunca colocar segredos em `Dockerfile`, `docker-compose.yml`, código-fonte, arquivos versionados, logs ou parâmetros de build.
- Em caso de exposição acidental, revogar/rotacionar imediatamente a credencial no painel do respectivo provedor.

### `.gitignore` mínimo

```gitignore
.env
.env.*
!.env.example
```

## 9. Configuração centralizada

Criar um módulo de configuração no Flask que carregue e valide as variáveis no início da aplicação.

- Em desenvolvimento, carregar `.env` com biblioteca apropriada (por exemplo, `python-dotenv`).
- Em produção, ler as variáveis injetadas pelo Dokploy/container.
- Falhar com mensagem clara na inicialização quando uma integração marcada como obrigatória não possuir configuração válida.
- Permitir que integrações opcionais permaneçam desabilitadas quando não configuradas, sem impedir a inicialização do restante do sistema.
- Nunca imprimir valores de segredos em mensagens de erro.

## 10. Tratamento transversal de erros e observabilidade

- Definir timeout explícito em toda chamada externa.
- Diferenciar erros de autenticação, validação, limite/cota, indisponibilidade e timeout.
- Retornar ao frontend mensagens amigáveis e sem detalhes internos ou credenciais.
- Registrar provedor, operação, duração, status HTTP e identificador de correlação.
- Mascarar tokens, chaves, telefones e dados pessoais nos logs.
- Implementar retentativas apenas para falhas transitórias e operações seguras para repetição.
- Não repetir automaticamente operações que possam gerar cobrança, disparo duplicado ou efeitos colaterais sem estratégia de idempotência.
- Disponibilizar health checks internos que indiquem o estado das integrações sem revelar segredos.

## 11. Segurança e privacidade

- Aplicar princípio do menor privilégio às chaves de API.
- Separar credenciais de desenvolvimento e produção.
- Restringir CORS às origens efetivamente utilizadas em cada ambiente; CORS não substitui autenticação.
- Proteger endpoints de webhook com assinatura/segredo, validação de payload e idempotência.
- Não armazenar dados pessoais retornados por provedores além do necessário para a finalidade da aplicação.
- Não enviar dados de passageiros ou informações pessoais a provedores quando não forem necessários à consulta.
- Não expor detalhes de exceções de provedores ao usuário final.

## 12. Critérios técnicos de aceite das integrações

- [ ] Nenhuma chave privada aparece no bundle/build do frontend.
- [ ] Todas as credenciais são lidas de variáveis de ambiente.
- [ ] `.env` está ignorado pelo Git e `.env.example` está versionado sem segredos.
- [ ] As variáveis necessárias estão documentadas para configuração no Dokploy.
- [ ] Chamadas Resend, Evolution e Ignav são realizadas exclusivamente pelo backend.
- [ ] O backend valida o ID Token do Google antes de localizar/criar usuário e emitir JWT próprio.
- [ ] Webhooks, quando habilitados, validam autenticidade e evitam processamento duplicado.
- [ ] Timeouts, tratamento de erros e logs seguros estão implementados.
- [ ] A ausência de uma integração opcional não impede a inicialização da aplicação.
- [ ] A pesquisa de voos preserva o `ignav_id` e solicita links de compra somente quando necessário.
- [ ] A interface informa que preços e disponibilidade de voos podem mudar e que a compra é concluída em ambiente externo.

## 13. Documentação oficial de referência

- Resend: https://resend.com/docs
- Evolution API: https://github.com/EvolutionAPI/evolution-api
- Ignav API: https://ignav.com/docs
- Ignav autenticação: https://ignav.com/docs/authentication
- Ignav links de compra: https://ignav.com/docs/booking-links
- Google Identity: https://developers.google.com/identity
- Google — validação de autenticação no backend: https://developers.google.com/identity/sign-in/web/backend-auth

---

**Decisão arquitetural:** integrações externas são responsabilidade do backend Flask. O frontend consome exclusivamente endpoints internos do SaaS. Credenciais privadas permanecem fora do código e são configuradas pelo mesmo conjunto de variáveis de ambiente em desenvolvimento e no Dokploy.
