# Requisitos do Produto --- SaaS de Monitoramento de Passagens Aéreas

**Documento:** `requisitos.md`\
**Versão:** 1.0\
**Status:** Baseline inicial para o MVP\
**Data:** 02/12/2026

------------------------------------------------------------------------

## 1. Visão geral do produto

### 1.1. Objetivo

Desenvolver uma plataforma SaaS para monitoramento de preços de
passagens aéreas, permitindo que usuários configurem múltiplos radares
de viagem e recebam notificações quando forem encontradas oportunidades
aderentes aos critérios definidos.

### 1.2. Problema

Encontrar passagens aéreas com preços acessíveis exige pesquisas
frequentes, acompanhamento de diferentes datas e disponibilidade de
tempo. O usuário pode perder boas oportunidades por não monitorar
continuamente as rotas de seu interesse.

### 1.3. Proposta de valor

**O usuário define para onde quer viajar, quando pretende viajar e
quanto deseja pagar. A plataforma monitora as oportunidades e avisa
quando encontra passagens aderentes.**

### 1.4. Conceito central: Radar de Viagem

Um Radar de Viagem representa uma intenção de viagem cadastrada pelo
usuário. Cada radar possui critérios próprios e funciona
independentemente dos demais.

Exemplo:

  Parâmetro           Exemplo
  ------------------- --------------------------------------
  Origem              Belo Horizonte (CNF)
  Destino             Orlando (MCO)
  Ida                 Intervalo de datas
  Volta               Intervalo de datas
  Passageiros         2 adultos
  Critério de preço   Até R\$ 2.500 ou 20% abaixo da média
  Frequência          A cada 6 horas
  Notificações        E-mail e WhatsApp
  Situação            Ativo

Os valores são ilustrativos e não representam disponibilidade ou preços
reais.

------------------------------------------------------------------------

## 2. Objetivos do produto

1.  Permitir que usuários registrem destinos e períodos de viagem de
    interesse.
2.  Monitorar preços de passagens de acordo com critérios configurados.
3.  Identificar oportunidades por preço máximo absoluto e/ou percentual
    abaixo do preço médio.
4.  Notificar o usuário sempre que uma nova oportunidade aderente for
    identificada.
5.  Evitar notificações duplicadas para a mesma oportunidade.
6.  Manter histórico de consultas e preços para apoiar a inteligência de
    preços.
7.  Direcionar o usuário para uma página externa na qual possa consultar
    ou concluir a compra.

------------------------------------------------------------------------

## 3. Escopo do MVP

### 3.1. Incluído no MVP

-   Cadastro e autenticação de usuários, incluindo autenticação Google.
-   Gerenciamento do perfil e preferências de notificação.
-   Cadastro de múltiplos radares por usuário.
-   Configuração de origem, destino, passageiros e datas flexíveis.
-   Configuração de critérios de preço.
-   Ativação, pausa, edição e exclusão de radares.
-   Monitoramento periódico com intervalo configurável e limites
    operacionais.
-   Consulta de ofertas por meio da integração de busca de voos definida
    em `apis.md`.
-   Registro do histórico de preços consultados.
-   Comparação com preço médio, quando houver dados suficientes.
-   Classificação de oportunidades.
-   Notificações por e-mail e WhatsApp, conforme canais habilitados.
-   Histórico de oportunidades e notificações.
-   Link externo para consultar a oferta e prosseguir com a compra.
-   Interface responsiva, mobile-first e com suporte a PWA.

### 3.2. Fora do escopo do MVP

-   Venda, reserva, emissão ou pagamento de passagens.
-   Garantia de disponibilidade ou manutenção do preço após a consulta.
-   Previsão de preços futuros por inteligência artificial.
-   Compra automática de passagens.
-   Montagem de roteiros turísticos.
-   Reserva de hotéis, aluguel de veículos ou passeios.
-   Programa de pontos, milhas ou gestão de fidelidade.
-   Comparação de preços de fontes que não estejam integradas e
    homologadas.

Funcionalidades fora do escopo poderão ser avaliadas em versões futuras.

------------------------------------------------------------------------

## 4. Atores e perfis

### 4.1. Visitante

Pessoa que acessa a plataforma sem estar autenticada.

### 4.2. Usuário autenticado

Pessoa que possui conta e pode gerenciar seu perfil, radares,
preferências, oportunidades e notificações.

### 4.3. Administrador

Perfil responsável por atividades administrativas e operacionais da
plataforma, incluindo acompanhamento de usuários, integrações e execução
dos monitoramentos, conforme permissões definidas.

### 4.4. Serviços externos

Sistemas integrados responsáveis por autenticação, consulta de voos e
envio de mensagens. As integrações e credenciais são especificadas em
`apis.md`.

------------------------------------------------------------------------

## 5. Requisitos funcionais (RF)

### 5.1. Autenticação e usuários

  -----------------------------------------------------------------------
  Código                              Requisito
  ----------------------------------- -----------------------------------
  RF001                               O sistema deve permitir que um
                                      visitante crie uma conta de
                                      usuário.

  RF002                               O sistema deve permitir
                                      autenticação por conta Google,
                                      conforme integração definida em
                                      `apis.md`.

  RF003                               O sistema deve permitir que o
                                      usuário encerre sua sessão.

  RF004                               O sistema deve permitir que o
                                      usuário visualize e atualize seus
                                      dados cadastrais permitidos.

  RF005                               O sistema deve permitir que o
                                      usuário configure e atualize seus
                                      canais de notificação.

  RF006                               O sistema deve permitir que o
                                      usuário solicite a exclusão de sua
                                      conta, observadas as obrigações
                                      legais de retenção de dados.
  -----------------------------------------------------------------------

### 5.2. Gerenciamento de radares

  -----------------------------------------------------------------------
  Código                              Requisito
  ----------------------------------- -----------------------------------
  RF007                               O sistema deve permitir que um
                                      usuário cadastre múltiplos radares
                                      de viagem.

  RF008                               O sistema deve permitir informar
                                      aeroporto ou cidade de origem.

  RF009                               O sistema deve permitir informar um
                                      ou mais destinos, quando suportado
                                      pela fonte de consulta.

  RF010                               O sistema deve permitir configurar
                                      viagens somente de ida ou de ida e
                                      volta.

  RF011                               O sistema deve permitir definir
                                      datas específicas ou intervalos
                                      flexíveis para a ida.

  RF012                               O sistema deve permitir definir
                                      datas específicas ou intervalos
                                      flexíveis para a volta, quando
                                      aplicável.

  RF013                               O sistema deve permitir informar a
                                      quantidade de passageiros e suas
                                      categorias, conforme suporte da
                                      fonte de consulta.

  RF014                               O sistema deve permitir configurar
                                      critérios de preço para cada radar.

  RF015                               O sistema deve permitir configurar
                                      a frequência de monitoramento
                                      dentro dos intervalos
                                      disponibilizados pela plataforma.

  RF016                               O sistema deve permitir ativar,
                                      pausar, editar e excluir cada radar
                                      independentemente.

  RF017                               O sistema deve apresentar a
                                      situação atual de cada radar.

  RF018                               O sistema deve validar os dados do
                                      radar antes de ativar seu
                                      monitoramento.

  RF019                               O sistema deve permitir consultar
                                      os detalhes e os critérios
                                      configurados em cada radar.
  -----------------------------------------------------------------------

### 5.3. Critérios de preço

  -----------------------------------------------------------------------
  Código                              Requisito
  ----------------------------------- -----------------------------------
  RF020                               O sistema deve permitir definir um
                                      preço máximo absoluto para a
                                      viagem.

  RF021                               O sistema deve permitir definir um
                                      percentual mínimo de desconto em
                                      relação ao preço médio estimado.

  RF022                               O sistema deve permitir utilizar
                                      somente o preço máximo, somente o
                                      percentual abaixo da média ou ambos
                                      os critérios.

  RF023                               Quando ambos os critérios forem
                                      configurados, o sistema deve
                                      considerar a oportunidade aderente
                                      quando atender a pelo menos um dos
                                      critérios, conforme regra de
                                      negócio RN006.

  RF024                               O sistema deve apresentar o preço
                                      encontrado e, quando disponível, o
                                      preço médio de referência utilizado
                                      na avaliação.

  RF025                               O sistema deve informar quando não
                                      houver dados históricos suficientes
                                      para calcular uma referência
                                      confiável.
  -----------------------------------------------------------------------

### 5.4. Monitoramento de voos

  -----------------------------------------------------------------------
  Código                              Requisito
  ----------------------------------- -----------------------------------
  RF026                               O sistema deve executar os
                                      monitoramentos dos radares ativos
                                      independentemente de o usuário
                                      estar conectado.

  RF027                               O sistema deve consultar a fonte de
                                      dados de voos configurada e
                                      habilitada para a plataforma.

  RF028                               O sistema deve respeitar a
                                      frequência configurada, os limites
                                      operacionais e as restrições da
                                      fonte de consulta.

  RF029                               O sistema deve avaliar os
                                      resultados encontrados em relação
                                      aos critérios de cada radar.

  RF030                               O sistema deve registrar os
                                      resultados relevantes das consultas
                                      para compor o histórico de preços.

  RF031                               O sistema deve registrar falhas de
                                      consulta e permitir novas
                                      tentativas conforme política
                                      operacional.

  RF032                               O sistema deve apresentar a data e
                                      hora da última execução e, quando
                                      aplicável, da próxima execução do
                                      radar.
  -----------------------------------------------------------------------

### 5.5. Inteligência e histórico de preços

  -----------------------------------------------------------------------
  Código                              Requisito
  ----------------------------------- -----------------------------------
  RF033                               O sistema deve manter histórico dos
                                      preços observados nas consultas
                                      realizadas.

  RF034                               O sistema deve calcular uma
                                      referência de preço médio a partir
                                      dos dados históricos disponíveis e
                                      comparáveis.

  RF035                               O cálculo deve considerar, quando
                                      os dados estiverem disponíveis,
                                      origem, destino, período sazonal,
                                      datas de viagem, duração, tipo de
                                      viagem e quantidade de passageiros.

  RF036                               O sistema deve identificar a
                                      quantidade e o período dos
                                      registros utilizados no cálculo da
                                      referência.

  RF037                               O sistema deve classificar as
                                      oportunidades em categorias de
                                      preço em relação à média.

  RF038                               O sistema deve permitir consultar o
                                      histórico de preços associado a um
                                      radar ou rota, conforme
                                      disponibilidade de dados.

  RF039                               O sistema não deve apresentar uma
                                      estimativa como confiável quando a
                                      quantidade ou qualidade dos dados
                                      for insuficiente.
  -----------------------------------------------------------------------

### 5.6. Oportunidades e notificações

  -----------------------------------------------------------------------
  Código                              Requisito
  ----------------------------------- -----------------------------------
  RF040                               O sistema deve registrar uma
                                      oportunidade quando uma oferta
                                      atender aos critérios de um radar
                                      ativo.

  RF041                               O sistema deve notificar o usuário
                                      sempre que identificar uma nova
                                      oportunidade aderente.

  RF042                               O sistema deve enviar notificações
                                      pelos canais habilitados pelo
                                      usuário, entre e-mail e WhatsApp.

  RF043                               A notificação deve apresentar,
                                      quando disponível, origem, destino,
                                      datas, horários, companhia aérea,
                                      preço, condições relevantes da
                                      tarifa e link externo.

  RF044                               O sistema deve evitar o envio
                                      repetido de notificações para a
                                      mesma oportunidade, conforme
                                      critérios de identificação
                                      definidos nas regras de negócio.

  RF045                               O sistema deve permitir que o
                                      usuário consulte as oportunidades
                                      encontradas.

  RF046                               O sistema deve manter histórico das
                                      notificações enviadas e seus
                                      respectivos estados de
                                      processamento.

  RF047                               O sistema deve informar quando uma
                                      oferta não puder mais ser
                                      confirmada ou quando os dados
                                      estiverem desatualizados, se essa
                                      informação estiver disponível.

  RF048                               O sistema deve disponibilizar um
                                      link externo para que o usuário
                                      consulte a oferta e prossiga com a
                                      compra fora da plataforma.
  -----------------------------------------------------------------------

### 5.7. Painel e administração

  -----------------------------------------------------------------------
  Código                              Requisito
  ----------------------------------- -----------------------------------
  RF049                               O sistema deve apresentar um painel
                                      com resumo dos radares do usuário.

  RF050                               O painel deve apresentar a
                                      quantidade de radares ativos,
                                      pausados e oportunidades
                                      encontradas.

  RF051                               O sistema deve permitir visualizar
                                      detalhes de cada oportunidade.

  RF052                               O sistema deve disponibilizar
                                      recursos administrativos para
                                      acompanhamento operacional dos
                                      monitoramentos e integrações,
                                      respeitando permissões de acesso.
  -----------------------------------------------------------------------

------------------------------------------------------------------------

## 6. Requisitos não funcionais (RNF)

  -----------------------------------------------------------------------
  Código                  Categoria               Requisito
  ----------------------- ----------------------- -----------------------
  RNF001                  Usabilidade             A interface deve adotar
                                                  abordagem mobile-first
                                                  e ser responsiva.

  RNF002                  PWA                     A aplicação deve
                                                  oferecer suporte a
                                                  Progressive Web App,
                                                  conforme
                                                  compatibilidade dos
                                                  navegadores.

  RNF003                  Segurança               Toda comunicação entre
                                                  cliente e servidor deve
                                                  utilizar HTTPS em
                                                  produção.

  RNF004                  Segurança               O sistema deve
                                                  implementar
                                                  autenticação e
                                                  autorização para
                                                  proteger recursos e
                                                  dados.

  RNF005                  Isolamento              Os dados de cada
                                                  usuário devem ser
                                                  acessíveis somente por
                                                  usuários devidamente
                                                  autorizados.

  RNF006                  Segredos                Chaves, tokens, senhas
                                                  e credenciais de
                                                  integrações devem ser
                                                  armazenados em
                                                  variáveis de ambiente
                                                  ou mecanismo seguro
                                                  equivalente, nunca no
                                                  código-fonte.

  RNF007                  Privacidade             O sistema deve observar
                                                  os princípios e
                                                  obrigações aplicáveis
                                                  da LGPD.

  RNF008                  Disponibilidade         O monitoramento deve
                                                  ser executado por
                                                  processos independentes
                                                  da sessão e da
                                                  navegação do usuário.

  RNF009                  Confiabilidade          O sistema deve
                                                  implementar mecanismos
                                                  para evitar
                                                  notificações
                                                  duplicadas.

  RNF010                  Escalabilidade          A solução deve permitir
                                                  aumento gradual de
                                                  usuários, radares e
                                                  consultas sem exigir
                                                  reformulação integral
                                                  da aplicação.

  RNF011                  Observabilidade         O sistema deve
                                                  registrar eventos
                                                  relevantes, erros e
                                                  falhas de integração,
                                                  sem expor credenciais
                                                  ou dados sensíveis nos
                                                  logs.

  RNF012                  Recuperação             O sistema deve possuir
                                                  procedimentos de backup
                                                  e recuperação dos dados
                                                  persistidos.

  RNF013                  Manutenibilidade        O código deve ser
                                                  organizado em
                                                  componentes e módulos
                                                  com responsabilidades
                                                  bem definidas.

  RNF014                  Compatibilidade         A interface deve
                                                  funcionar nas versões
                                                  atuais dos principais
                                                  navegadores para
                                                  desktop e dispositivos
                                                  móveis.

  RNF015                  Desempenho              As operações
                                                  interativas da
                                                  aplicação devem
                                                  responder em tempo
                                                  adequado, sem aguardar
                                                  a conclusão de
                                                  consultas externas
                                                  demoradas.

  RNF016                  Integração              Falhas ou
                                                  indisponibilidade de
                                                  serviços externos não
                                                  devem interromper toda
                                                  a aplicação.

  RNF017                  Integridade             O sistema deve
                                                  preservar a
                                                  consistência dos
                                                  radares, consultas,
                                                  oportunidades e
                                                  notificações, inclusive
                                                  diante de
                                                  reprocessamentos.

  RNF018                  Configurabilidade       Frequências, limites
                                                  operacionais e
                                                  parâmetros de
                                                  classificação devem ser
                                                  configuráveis sem
                                                  alteração do código
                                                  sempre que aplicável.

  RNF019                  Implantação             A aplicação deve ser
                                                  implantável no ambiente
                                                  Docker Compose e no
                                                  processo de deploy
                                                  definido em `stack.md`.

  RNF020                  Internacionalização     Valores monetários
                                                  devem ser apresentados
                                                  com moeda identificada
                                                  e formatação adequada à
                                                  localidade do usuário.
  -----------------------------------------------------------------------

### 6.1. Metas não funcionais a validar

Os valores abaixo são propostas iniciais e deverão ser confirmados
durante o desenho técnico e os testes:

-   Disponibilidade mensal desejada: 99,5%, desconsiderando manutenções
    previamente comunicadas.
-   Tempo de resposta: até 2 segundos para 95% das operações comuns de
    leitura e navegação, desconsiderando dependências externas.
-   Processamento de notificações: iniciar o envio em até 5 minutos após
    a identificação e persistência da oportunidade, quando os serviços
    externos estiverem disponíveis.
-   Recuperação: definir objetivos de RPO e RTO antes da entrada em
    produção.

------------------------------------------------------------------------

## 7. Regras de negócio (RN)

### 7.1. Radares

  -----------------------------------------------------------------------
  Código                              Regra
  ----------------------------------- -----------------------------------
  RN001                               Um usuário poderá possuir múltiplos
                                      radares, sujeitos a eventuais
                                      limites comerciais ou operacionais
                                      da plataforma.

  RN002                               Cada radar deverá possuir
                                      configurações independentes dos
                                      demais radares do usuário.

  RN003                               Um radar deverá conter, no mínimo,
                                      origem, destino, tipo de viagem e
                                      critérios de datas válidos.

  RN004                               Um radar pausado ou excluído não
                                      deverá gerar novas consultas de
                                      monitoramento. Consultas já
                                      iniciadas deverão ser finalizadas
                                      ou canceladas de forma controlada.

  RN005                               A frequência de monitoramento
                                      deverá respeitar os intervalos
                                      permitidos pela plataforma e os
                                      limites da fonte de consulta.
  -----------------------------------------------------------------------

### 7.2. Critérios de preço e aderência

  -----------------------------------------------------------------------
  Código                              Regra
  ----------------------------------- -----------------------------------
  RN006                               Quando o usuário configurar preço
                                      máximo e percentual abaixo da média
                                      simultaneamente, a oportunidade
                                      será considerada aderente se
                                      atender a pelo menos um dos
                                      critérios.

  RN007                               O preço comparado deverá
                                      representar a mesma composição de
                                      viagem, incluindo passageiros, tipo
                                      de viagem e condições relevantes
                                      disponíveis.

  RN008                               O preço médio deverá ser calculado
                                      com base em registros históricos
                                      comparáveis, considerando
                                      sazonalidade e características da
                                      viagem sempre que os dados
                                      permitirem.

  RN009                               O sistema deverá identificar o
                                      período, a quantidade de
                                      observações e os critérios usados
                                      para formar a referência de preço
                                      médio.

  RN010                               Quando não houver histórico
                                      suficiente, o sistema deverá
                                      indicar referência indisponível ou
                                      confiança insuficiente, sem
                                      inventar ou extrapolar uma média
                                      como se fosse confiável.

  RN011                               A classificação inicial será:
                                      Excelente (30% ou mais abaixo da
                                      média); Ótima (20% a menos de 30%
                                      abaixo); Boa (10% a menos de 20%
                                      abaixo); Regular (de 0% a menos de
                                      10% abaixo); Acima da média (preço
                                      superior à média).

  RN012                               Os limites percentuais de
                                      classificação deverão ser
                                      parametrizáveis.

  RN013                               A moeda e a composição do preço
                                      deverão ser consideradas na
                                      comparação. Conversões cambiais,
                                      taxas e bagagens só poderão ser
                                      comparadas quando houver dados
                                      compatíveis.
  -----------------------------------------------------------------------

### 7.3. Notificações e duplicidade

  -----------------------------------------------------------------------
  Código                              Regra
  ----------------------------------- -----------------------------------
  RN014                               Toda nova oportunidade aderente
                                      deverá gerar uma tentativa de
                                      notificação nos canais habilitados
                                      pelo usuário.

  RN015                               O sistema deverá identificar uma
                                      oportunidade por atributos que
                                      permitam distinguir rota, datas,
                                      passageiros, voo, tarifa e fonte,
                                      conforme dados disponíveis.

  RN016                               A mesma oportunidade não deverá
                                      gerar notificações repetidas apenas
                                      porque foi retornada em consultas
                                      posteriores.

  RN017                               Uma alteração relevante de preço ou
                                      de condições poderá ser tratada
                                      como uma nova oportunidade e gerar
                                      nova notificação, conforme política
                                      de deduplicação.

  RN018                               Falhas no envio deverão ser
                                      registradas e poderão ser
                                      reprocessadas sem criar
                                      notificações duplicadas.

  RN019                               O envio por um canal não deverá
                                      impedir a tentativa de envio por
                                      outro canal habilitado.
  -----------------------------------------------------------------------

### 7.4. Compra e disponibilidade

  -----------------------------------------------------------------------
  Código                              Regra
  ----------------------------------- -----------------------------------
  RN020                               A plataforma não realizará
                                      reservas, pagamentos ou emissão de
                                      passagens no MVP.

  RN021                               A compra será realizada em ambiente
                                      externo, sob responsabilidade do
                                      usuário e do fornecedor da oferta.

  RN022                               Preços e disponibilidade podem
                                      mudar entre a consulta e o acesso
                                      ao fornecedor.

  RN023                               A plataforma deverá apresentar o
                                      momento da consulta e não poderá
                                      garantir que o preço anunciado
                                      continuará disponível.
  -----------------------------------------------------------------------

### 7.5. Operação e dados

  -----------------------------------------------------------------------
  Código                              Regra
  ----------------------------------- -----------------------------------
  RN024                               Consultas deverão respeitar
                                      limites, políticas e
                                      disponibilidade da API integrada.

  RN025                               Resultados de consulta deverão
                                      registrar sua origem e momento de
                                      obtenção.

  RN026                               Dados históricos inválidos,
                                      incompletos ou não comparáveis não
                                      deverão contaminar o cálculo da
                                      média.

  RN027                               O tratamento e a retenção de dados
                                      pessoais deverão observar a
                                      política de privacidade e a
                                      legislação aplicável.
  -----------------------------------------------------------------------

------------------------------------------------------------------------

## 8. Fluxos principais

### 8.1. Cadastro e configuração de radar

1.  O usuário acessa a plataforma e autentica-se.
2.  Acessa a área de radares.
3.  Solicita a criação de um novo radar.
4.  Informa origem e destino.
5.  Define se a viagem será somente de ida ou ida e volta.
6.  Informa datas específicas ou intervalos flexíveis.
7.  Informa passageiros.
8.  Escolhe o critério de preço: máximo absoluto, percentual abaixo da
    média ou ambos.
9.  Configura a frequência de monitoramento permitida.
10. Seleciona os canais de notificação disponíveis.
11. Confirma o cadastro.
12. O sistema valida e ativa o radar.

### 8.2. Monitoramento e identificação de oportunidade

1.  O mecanismo de monitoramento identifica radares ativos que devem ser
    consultados.
2.  Consulta a fonte de voos integrada.
3.  Registra os resultados relevantes.
4.  Obtém ou calcula a referência de preço médio, quando houver dados
    suficientes.
5.  Compara as ofertas com os critérios do radar.
6.  Identifica as ofertas aderentes.
7.  Verifica se a oportunidade já foi notificada.
8.  Persiste a nova oportunidade e cria os eventos de notificação
    necessários.
9.  Processa os envios pelos canais habilitados.
10. Atualiza o histórico e o estado do processamento.

### 8.3. Consulta de oportunidade

1.  O usuário recebe uma notificação.
2.  Acessa a plataforma ou o link da oportunidade.
3.  Visualiza os dados disponíveis da oferta, o preço e o momento da
    consulta.
4.  Acessa o fornecedor externo para verificar disponibilidade e
    condições atuais.
5.  Se desejar, prossegue com a compra no ambiente externo.

### 8.4. Pausa ou edição de radar

1.  O usuário seleciona um radar.
2.  Solicita pausa ou edição.
3.  O sistema atualiza sua configuração e situação.
4.  O monitoramento futuro passa a respeitar a nova situação e os novos
    critérios.
5.  O histórico já registrado é preservado conforme a política de
    retenção.

------------------------------------------------------------------------

## 9. Critérios de aceitação do MVP

O MVP será considerado funcionalmente apto quando os seguintes cenários
forem demonstrados:

1.  Um usuário consegue criar uma conta e autenticar-se por Google.
2.  Um usuário consegue cadastrar pelo menos dois radares com critérios
    diferentes.
3.  Cada radar pode ser editado, pausado e reativado independentemente.
4.  O usuário consegue configurar datas flexíveis e frequência de
    monitoramento permitida.
5.  O usuário consegue configurar preço máximo, percentual abaixo da
    média ou ambos.
6.  O sistema executa consultas sem depender de o usuário estar
    conectado.
7.  O sistema registra os resultados e identifica ofertas aderentes.
8.  O sistema não apresenta preço médio confiável quando os dados forem
    insuficientes.
9.  O sistema classifica oportunidades quando houver referência válida.
10. O sistema envia alertas pelos canais habilitados.
11. O sistema evita notificar repetidamente a mesma oportunidade.
12. O usuário consegue consultar oportunidades e histórico.
13. A oportunidade apresenta o momento da consulta e um link externo,
    quando fornecido pela fonte.
14. Falhas de integração são registradas e não derrubam toda a
    aplicação.
15. Os dados de um usuário não podem ser acessados por outro usuário sem
    autorização.

------------------------------------------------------------------------

## 10. Restrições e premissas

1.  A qualidade, cobertura, frequência e disponibilidade das ofertas
    dependem da API de busca de voos integrada.
2.  O sistema só poderá monitorar combinações de aeroportos, datas,
    passageiros e tarifas suportadas pela fonte.
3.  A frequência configurável pelo usuário estará limitada às
    capacidades técnicas, comerciais e contratuais da API.
4.  O preço médio depende da disponibilidade e qualidade dos dados
    históricos acumulados pela plataforma.
5.  A classificação de oportunidade é indicativa e não constitui
    garantia de que o preço seja o menor disponível no mercado.
6.  Preços podem sofrer alterações, taxas ou indisponibilidade após a
    consulta.
7.  Os canais de notificação dependem da configuração e disponibilidade
    dos respectivos provedores.
8.  Regras comerciais, limites por usuário e planos de assinatura não
    estão definidos neste documento e poderão ser especificados
    posteriormente.

------------------------------------------------------------------------

## 11. Dependências e documentos relacionados

Este documento define o comportamento esperado do produto sem determinar
a implementação técnica detalhada.

  -----------------------------------------------------------------------
  Documento                           Responsabilidade
  ----------------------------------- -----------------------------------
  `stack.md`                          Tecnologias, arquitetura,
                                      infraestrutura, execução e
                                      implantação.

  `ux.md`                             Identidade visual, experiência,
                                      navegação, componentes e
                                      comportamento da interface.

  `apis.md`                           Integrações externas, autenticação,
                                      provedores, configuração e gestão
                                      de credenciais.

  `requisitos.md`                     Visão do produto, escopo, RF, RNF,
                                      regras de negócio e critérios de
                                      aceitação.
  -----------------------------------------------------------------------

As decisões técnicas devem respeitar os requisitos deste documento e as
definições dos documentos relacionados. Em caso de conflito, as decisões
devem ser registradas e os documentos afetados atualizados.

------------------------------------------------------------------------

## 12. Evoluções futuras

As funcionalidades abaixo não fazem parte do MVP, mas poderão ser
avaliadas após validação do produto:

-   Previsão de tendências e possíveis variações de preços.
-   Sugestões automáticas de destinos com base no orçamento.
-   Alertas de oportunidades em aeroportos próximos.
-   Flexibilidade avançada de duração da viagem.
-   Comparação de bagagem, escalas e condições tarifárias.
-   Relatórios de evolução de preços.
-   Preferências por companhias aéreas e duração máxima de conexões.
-   Planos de assinatura com limites e benefícios diferentes.
-   Aplicativos móveis nativos.
-   Recursos de inteligência artificial para interpretação de
    preferências e descoberta de oportunidades.

------------------------------------------------------------------------

## 13. Decisões do MVP (antigos pontos em aberto)

Os pontos abaixo foram decididos em 03/12/2026. Todos os valores
numéricos devem ser parametrizáveis pelo administrador.

1.  **Limite de radares por usuário:** até 3 radares ativos por
    usuário no MVP.
2.  **Frequências de monitoramento:** 6h, 12h ou 24h, com padrão de
    12h. Um radar com datas flexíveis consulta no máximo 7 combinações
    de datas por execução.
3.  **Média confiável:** mínimo de 10 observações em pelo menos 7 dias
    distintos, dentro de uma janela de 60 dias, para a mesma rota, tipo
    de viagem e faixa de antecedência. Abaixo disso, a referência é
    exibida como insuficiente e apenas o critério de preço máximo é
    avaliado.
4.  **Bagagem, taxas e moedas:** consultas com `market=BR`; somente
    preços em BRL entram na comparação e na média, sem conversão
    cambial. O preço considerado é o total retornado pela API para
    todos os passageiros do radar. Bagagem é tratada como filtro do
    radar (por exemplo, "com mala despachada"), não como valor somado.
5.  **Nova oportunidade notificável:** a mesma oportunidade (rota,
    datas, voo e tarifa) só gera nova notificação se o preço cair 5% ou
    mais em relação ao último aviso, ou se a oportunidade subir de
    categoria (RN011). Cada radar envia no máximo uma mensagem por
    execução, com até as 3 melhores ofertas.
6.  **Retenção:** observações brutas de preço por 90 dias; resumo
    diário (mínimo e mediana) por 2 anos para o cálculo da média;
    notificações por 12 meses; logs de falha de consulta por 30 dias.
    Na exclusão da conta, os dados pessoais são apagados e o histórico
    de preços é mantido de forma anonimizada.
7.  **Limites e custos:** a Ignav cobra US$ 2 por 1.000 consultas
    bem-sucedidas, sem limite de taxa (referência de 03/12/2026).
    Estimativa de cerca de US$ 2,50 por usuário/mês no padrão de 12h e
    US$ 5 no pior caso. Controles: cache de 1h para consultas idênticas
    entre usuários, teto mensal de gasto configurável com alerta em 80%
    e espaçamento das execuções ao atingir o teto. A Evolution API não
    tem custo por mensagem, mas há risco de bloqueio do número; o
    e-mail (Resend) é o canal garantido.
8.  **Sem link direto de compra:** o link é solicitado apenas no
    momento da notificação. Se a API não retornar link (404), a
    notificação é enviada mesmo assim, com "link indisponível" e os
    dados do voo (companhia, número e horários). Nenhuma URL de compra é
    montada manualmente.

------------------------------------------------------------------------

**Fim do documento.**
