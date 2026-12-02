# UX.md — Diretrizes de experiência e interface
## SaaS de busca de passagens aéreas

**Status:** Diretrizes de UX/UI  
**Referência visual:** site Ignav — https://ignav.com/  
**Escopo:** identidade visual, linguagem de interface, padrões de interação, responsividade e acessibilidade.  
**Fora do escopo neste momento:** requisitos funcionais, regras de negócio, integrações, arquitetura, modelo de dados e especificação técnica de APIs.

---

## 1. Objetivo deste documento

Definir a experiência visual e os padrões de interface que deverão orientar o desenvolvimento do SaaS de busca de passagens aéreas.

A interface deverá adotar a identidade visual do site Ignav como referência principal, preservando seus elementos característicos:

- Estética editorial, minimalista e tecnológica.
- Fundo creme/off-white como superfície predominante.
- Contraste forte entre preto, creme, vermelho e azul.
- Tipografia sem serifa para leitura e títulos, combinada com tipografia monoespaçada em elementos de navegação, ações e dados técnicos.
- Bordas pretas espessas e sombras duras (*brutalist shadows*).
- Botões de alto contraste, com aparência sólida e feedback físico ao interagir.
- Separadores marcantes entre seções.
- Composição limpa, com bastante respiro e hierarquia visual evidente.

A referência não deverá ser copiada como uma landing page institucional. Seus fundamentos visuais serão adaptados a uma aplicação SaaS, com foco em pesquisa, comparação e leitura de opções de voos.

## 2. Princípios de experiência

### 2.1 Clareza antes de decoração
A busca de voos envolve muitos dados. A interface deve priorizar leitura rápida, comparação e compreensão de preços, horários, duração, escalas e condições.

### 2.2 Busca como ação central
A pesquisa de passagens deve ser o principal ponto de atenção da experiência. O usuário deve identificar facilmente onde informar origem, destino, datas e passageiros.

### 2.3 Informação em camadas
Apresentar primeiro os dados essenciais. Detalhes complementares devem aparecer em áreas secundárias, expansões ou visualizações específicas, evitando sobrecarregar os resultados.

### 2.4 Consistência visual
Todos os módulos devem utilizar os mesmos tokens de cor, tipografia, bordas, sombras, espaçamentos e estados de interação.

### 2.5 Mobile-first
A experiência deve ser projetada primeiro para telas pequenas e ampliada progressivamente para tablets e desktops. Não criar uma interface desktop reduzida artificialmente para celular.

### 2.6 Feedback perceptível
Ações, seleções, carregamentos, erros e estados vazios devem ter respostas visuais claras. O usuário nunca deve ficar sem saber se uma ação foi registrada.

---

## 3. Identidade visual

### 3.1 Paleta de cores

A paleta abaixo foi identificada a partir da aparência do site e das classes presentes no HTML fornecido. Cores com valor hexadecimal explicitamente identificado estão marcadas como exatas; outras são aproximações visuais ou equivalências de tokens Tailwind e devem ser validadas contra os arquivos CSS originais, caso sejam disponibilizados.

| Token | Valor | Uso |
|---|---|---|
| `cream` | `#F8F7F3` | Fundo principal, superfícies claras e áreas de formulário. Valor observado no `theme-color` do site. |
| `black` | `#000000` | Texto principal, bordas, divisórias e superfícies de alto contraste. |
| `red-500` | `#EF4444` | Ação primária, CTA, destaques e estados de ênfase. Equivalente Tailwind padrão. |
| `red-600` | `#DC2626` | Variação para links e ênfase textual. Equivalente Tailwind padrão. |
| `horizon` | Azul médio/vivo | Cor de destaque institucional, grandes áreas de chamada e elementos gráficos. O HTML utiliza o token `horizon`; o HEX exato não está declarado no HTML recebido. |
| `white` | `#FFFFFF` | Superfícies alternativas, cartões e áreas de contraste. |
| `gray-700` | `#374151` | Texto secundário em superfícies claras. |
| `gray-600` | `#4B5563` | Texto auxiliar e descrições. |
| `gray-900` | `#111827` | Painéis escuros, blocos de dados e áreas de código. |

**Orientações de uso:**

- O creme deve dominar a interface; evitar branco puro como fundo global.
- O preto deve estruturar a interface por meio de texto, bordas e divisórias.
- O vermelho deve ser reservado principalmente para ações importantes. Não usar vermelho em excesso.
- O azul `horizon` deve funcionar como cor de apoio e destaque, não competir com o CTA vermelho.
- Não introduzir gradientes, glassmorphism, sombras difusas ou paletas pastel que descaracterizem a referência.
- Cores semânticas (sucesso, alerta e erro) podem ser adicionadas com moderação, sem substituir a paleta institucional.

### 3.2 Tipografia

A referência utiliza uma combinação visual de fonte sem serifa e fonte monoespaçada. O HTML recebido demonstra o uso das famílias genéricas `font-sans` e `font-mono`, mas não permite confirmar o nome de uma família tipográfica específica.

**Diretriz:**

- **Fonte principal (`sans`):** utilizar uma família sem serifa moderna, de alta legibilidade, com pesos regular, medium, semibold e bold. Preferir a pilha padrão equivalente à utilizada pelo Tailwind, salvo definição posterior da família exata.
- **Fonte de apoio (`mono`):** utilizar uma família monoespaçada para navegação, botões, códigos, identificadores, horários compactos e pequenos rótulos técnicos.
- Não utilizar fontes decorativas ou manuscritas.

**Hierarquia sugerida:**

| Elemento | Desktop | Mobile | Peso |
|---|---:|---:|---|
| Título principal de página | 36–48 px | 28–34 px | 700 |
| Título de seção | 28–36 px | 24–28 px | 700 |
| Título de cartão | 18–22 px | 17–20 px | 700 |
| Texto principal | 16–18 px | 16 px | 400–500 |
| Texto auxiliar | 14 px | 13–14 px | 400 |
| Rótulo de campo | 13–14 px | 13–14 px | 600 |
| Botões e navegação | 13–16 px | 13–15 px | 700, mono quando apropriado |
| Preço em destaque | 24–32 px | 22–28 px | 700 |

Usar `tracking-tight` em títulos e espaçamento de letras discreto em elementos monoespaçados, seguindo a referência.

### 3.3 Bordas e contornos

A borda é um elemento importante da identidade Ignav.

- Bordas estruturais: pretas, sólidas, com espessura de 3 ou 4 px.
- Campos de formulário: borda preta de 2 a 3 px, com fundo creme ou branco.
- Cartões destacados: borda preta de 3 a 4 px.
- Separadores entre grandes áreas: borda inferior preta de 3 a 4 px.
- Evitar bordas excessivamente arredondadas. Preferir cantos retos ou arredondamento mínimo e consistente.
- Não misturar cartões brutalistas com componentes de aparência excessivamente arredondada.

### 3.4 Sombras

Adotar sombras duras, deslocadas, sem desfoque, como na referência:

- Sombra padrão: deslocamento aproximado de 4 px na horizontal e 4 px na vertical, sem blur.
- Sombra compacta: deslocamento aproximado de 2 px.
- Hover/active: deslocar o componente levemente para baixo e para a direita e reduzir ou remover a sombra.
- Não utilizar sombras suaves, extensas ou luminosas como padrão.

### 3.5 Ícones e ilustrações

- Preferir ícones lineares, simples e de traço consistente.
- Utilizar ícones reconhecíveis para avião, origem, destino, calendário, passageiros, bagagem, relógio, escalas, filtros e ordenação.
- Ícones devem complementar rótulos; não substituir textos importantes.
- Mapas, rotas e elementos geográficos podem utilizar azul e tons neutros, com linhas de rota em vermelho ou preto.
- Evitar ilustrações genéricas de bancos de imagem como decoração de áreas funcionais.

---

## 4. Linguagem visual da aplicação

A aplicação deve parecer uma ferramenta digital confiável e objetiva, com personalidade visual. A estética brutalista da Ignav deverá ser aplicada com equilíbrio: a interface pode ser marcante sem prejudicar a densidade de informação necessária à comparação de voos.

### 4.1 Estrutura geral

- Fundo global creme.
- Conteúdo organizado em áreas bem delimitadas.
- Cabeçalho com identidade, navegação principal e ações de conta.
- Área de conteúdo com largura máxima controlada em telas grandes.
- Seções separadas por linhas pretas fortes quando fizer sentido.
- Superfícies brancas ou creme para cartões e formulários.
- Áreas escuras reservadas para conteúdo que demande contraste ou leitura técnica.

### 4.2 Cabeçalho e navegação

- Marca no lado esquerdo.
- Navegação principal objetiva.
- Ação principal destacada em vermelho, com borda preta e sombra dura.
- Em telas pequenas, substituir a navegação horizontal por menu compacto acessível.
- Manter altura e espaçamentos consistentes entre páginas.
- Não esconder ações essenciais em menus secundários no mobile.

### 4.3 Formulários e campos

Os campos devem ter aparência sólida e claramente identificável.

- Rótulo sempre visível, preferencialmente acima do campo.
- Altura confortável para toque.
- Bordas escuras e contraste suficiente.
- Placeholder como orientação complementar, nunca como único rótulo.
- Estados de foco evidentes.
- Campos relacionados devem ser agrupados visualmente.
- Erros devem aparecer junto ao campo correspondente, com texto explicativo.
- Não depender apenas de cor para comunicar erro ou seleção.

### 4.4 Cartões

- Borda escura e sólida.
- Fundo creme ou branco.
- Sombra dura somente quando contribuir para hierarquia.
- Padding consistente.
- Títulos e informações organizados em níveis claros.
- Evitar excesso de cartões aninhados.
- Em listas densas, priorizar separadores e agrupamentos em vez de transformar cada informação em um pequeno cartão.

### 4.5 Botões

**Primário**
- Fundo vermelho `#EF4444`.
- Texto creme ou branco com contraste adequado.
- Borda preta de 3–4 px.
- Tipografia bold, preferencialmente monoespaçada.
- Sombra dura.
- Feedback de hover/active com deslocamento físico discreto.

**Secundário**
- Fundo creme ou branco.
- Texto preto.
- Borda preta de 3–4 px.
- Sombra dura compatível com o botão primário.

**Terciário**
- Aparência de link ou botão textual.
- Sem sombra.
- Usar para ações de menor importância.

**Estados**
- `default`: aparência normal.
- `hover`: deslocamento discreto e redução da sombra.
- `active`: feedback de pressionamento.
- `focus-visible`: contorno de foco bem visível.
- `disabled`: contraste reduzido, sem parecer clicável.
- `loading`: indicador de processamento e prevenção de acionamento repetido.

---

## 5. Diretrizes para experiências de busca e comparação

Esta seção descreve orientações de interface, não requisitos funcionais ou regras de negócio.

### 5.1 Área de pesquisa

A área de pesquisa deve ser visualmente dominante e fácil de localizar.

- Agrupar origem e destino em um mesmo conjunto visual.
- Diferenciar visualmente os campos de origem e destino.
- O controle de inversão de rota deve ser compacto, mas fácil de tocar.
- Datas de ida e volta devem ser apresentadas de forma clara.
- Quantidade de passageiros e classe devem ter rótulos explícitos.
- A ação de pesquisar deve ser o CTA primário.
- Em mobile, organizar os campos em coluna, sem comprimir controles lado a lado.
- Em desktop, aproveitar o espaço horizontal para reduzir a altura do formulário, mantendo alinhamento e espaçamento.

### 5.2 Resultados de voos

A lista de resultados deve favorecer a comparação rápida.

**Ordem visual recomendada para cada opção:**

1. Companhia aérea e identificação do voo.
2. Horários de partida e chegada.
3. Aeroportos/cidades de origem e destino.
4. Duração total e informação de escalas.
5. Preço total em destaque.
6. Ação associada à opção.

- O preço deve ser um dos elementos de maior destaque do resultado.
- Horários devem ser legíveis e alinhados.
- Duração e escalas devem ter apresentação compacta.
- Informações secundárias não devem competir com preço e horários.
- Diferenciar claramente voos diretos, com uma escala e com múltiplas escalas.
- Evitar tabelas horizontais extensas em telas pequenas.
- Em desktop, permitir comparação visual em uma lista consistente.

### 5.3 Filtros e ordenação

- Filtros devem estar agrupados por categoria.
- Mostrar visualmente quais filtros estão ativos.
- Oferecer forma clara de limpar filtros.
- Em desktop, filtros podem ocupar uma coluna lateral.
- Em mobile, filtros devem abrir em painel ou modal de fácil fechamento, sem perder o contexto da busca.
- Ordenação deve ser identificável e acessível.
- Não esconder a ordenação em uma área de difícil acesso.

### 5.4 Preços e informações monetárias

- Exibir moeda de forma explícita.
- Utilizar formatação local adequada ao idioma e à moeda selecionada.
- Destacar o valor total, evitando que o usuário confunda preço por pessoa com preço da viagem.
- Informações sobre taxas, bagagem ou condições devem ser apresentadas com hierarquia secundária, mas sem ficarem ocultas de forma enganosa.
- Não usar somente cores para indicar melhor preço ou variação.

### 5.5 Estados de interface

Prever visualmente os seguintes estados, sem definir neste documento a lógica que os dispara:

- Estado inicial, antes de uma pesquisa.
- Pesquisa em andamento.
- Resultados encontrados.
- Nenhum resultado encontrado.
- Erro ou indisponibilidade temporária.
- Atualização de resultados.
- Filtros aplicados.
- Detalhes de uma opção expandidos.
- Ação indisponível.
- Sessão ou área de conta sem dados, quando aplicável.

Os estados devem preservar a identidade Ignav e comunicar claramente o que está acontecendo.

---

## 6. Responsividade e mobile-first

### 6.1 Diretriz geral

Construir a experiência para funcionar bem a partir de 320 px de largura, sem rolagem horizontal da página.

### 6.2 Mobile

- Conteúdo em coluna única.
- Campos com largura total.
- Alvos de toque com pelo menos 44 × 44 px.
- Texto de formulário com tamanho mínimo de 16 px para evitar zoom automático em navegadores móveis.
- Botões primários com largura total quando forem a ação principal do formulário.
- Resultados apresentados em cartões ou blocos empilhados.
- Informações essenciais no primeiro nível; detalhes complementares podem ser expandidos.
- Navegação compacta e acessível.
- Espaçamento suficiente entre controles.
- Evitar tabelas largas e textos truncados.

### 6.3 Tablet

- Usar grades de duas colunas quando houver espaço.
- Manter formulários organizados e resultados legíveis.
- Evitar simplesmente ampliar componentes de mobile sem reorganizar a hierarquia.

### 6.4 Desktop

- Aproveitar o espaço horizontal sem esticar excessivamente linhas de texto.
- Utilizar largura máxima de conteúdo consistente.
- Formulário de busca pode ser horizontal.
- Resultados podem combinar lista principal e filtros laterais.
- Manter a mesma linguagem de bordas, sombras e tipografia do mobile.

### 6.5 Breakpoints de referência

Os breakpoints devem seguir uma escala consistente, compatível com Tailwind:

- `sm`: 640 px
- `md`: 768 px
- `lg`: 1024 px
- `xl`: 1280 px
- `2xl`: 1536 px

Os breakpoints são referências de composição; a decisão de layout deve considerar o espaço real disponível, não apenas o dispositivo presumido.

---

## 7. Acessibilidade e usabilidade

- Contraste mínimo adequado para textos e controles.
- Navegação completa por teclado.
- Indicador de foco visível.
- Rótulos associados corretamente aos campos.
- Mensagens de erro compreensíveis e próximas ao controle correspondente.
- Ícones decorativos ocultos de leitores de tela; ícones funcionais com nome acessível.
- Não depender exclusivamente de cor, posição ou animação para transmitir informação.
- Respeitar preferência por redução de movimento.
- Evitar animações longas ou que atrasem ações.
- Garantir leitura em zoom e em diferentes tamanhos de tela.
- Alvos de toque com dimensões confortáveis.

---

## 8. Microinterações e movimento

A referência utiliza transições curtas e feedback físico nos botões. A aplicação deve seguir essa abordagem.

- Transições curtas, em geral entre 120 e 200 ms.
- Hover discreto em botões e links.
- Deslocamento de 1 a 4 px em ações com sombra dura.
- Feedback visual imediato em seleção de campos e filtros.
- Skeletons ou indicadores de carregamento com baixo ruído visual.
- Não animar continuamente elementos sem necessidade.
- Respeitar `prefers-reduced-motion`.

---

## 9. Padrões de conteúdo e linguagem

- Idioma padrão da interface: português do Brasil.
- Usar linguagem direta, simples e objetiva.
- Evitar jargões técnicos desnecessários.
- Datas, horários e valores devem seguir convenções brasileiras quando aplicável.
- Usar termos consistentes para origem, destino, ida, volta, passageiros, escalas, duração e preço.
- Textos de botões devem indicar ação: “Buscar voos”, “Aplicar filtros”, “Limpar filtros”.
- Mensagens de erro devem explicar o problema em linguagem simples e, quando possível, indicar o próximo passo.

---

## 10. Tokens de design sugeridos

Os tokens abaixo servem como referência para implementação em CSS variables ou tema do Tailwind. Os valores de cor explicitamente identificados devem ser preservados. O token `horizon` deve ser ajustado quando o CSS original da referência estiver disponível.

```css
:root {
  /* Cores */
  --color-cream: #F8F7F3;
  --color-black: #000000;
  --color-white: #FFFFFF;
  --color-red: #EF4444;
  --color-red-dark: #DC2626;
  --color-horizon: #0876A8; /* aproximação visual; validar HEX original */
  --color-gray-700: #374151;
  --color-gray-600: #4B5563;
  --color-gray-900: #111827;

  /* Tipografia */
  --font-sans: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont,
    "Segoe UI", sans-serif;
  --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas,
    "Liberation Mono", monospace;

  /* Bordas */
  --border-strong: 4px solid var(--color-black);
  --border-default: 3px solid var(--color-black);
  --border-field: 2px solid var(--color-black);

  /* Sombras duras */
  --shadow-brutal: 4px 4px 0 var(--color-black);
  --shadow-brutal-sm: 2px 2px 0 var(--color-black);

  /* Espaçamento e forma */
  --radius-default: 2px;
  --content-max-width: 1280px;

  /* Movimento */
  --transition-fast: 120ms ease;
  --transition-default: 180ms ease;
}
```

**Observação:** o valor `--color-horizon` acima é uma aproximação baseada na captura de tela, não um valor confirmado pelo CSS original. Não tratar esse HEX como definitivo.

---

## 11. Diretrizes de consistência para implementação

- Centralizar cores, tipografia, bordas e sombras em tokens.
- Evitar valores visuais aleatórios diretamente nos componentes.
- Criar componentes reutilizáveis para botões, campos, cartões, badges, alertas, filtros e estados vazios.
- Garantir que todos os componentes tenham estados `hover`, `focus`, `active`, `disabled` e `loading` quando aplicável.
- Não misturar bibliotecas ou estilos com linguagens visuais conflitantes.
- Manter consistência entre páginas públicas e área autenticada.
- Componentes funcionais de alta densidade devem continuar visualmente alinhados à identidade Ignav, mesmo quando exigirem mais informação.

---

## 12. O que não fazer

- Não transformar a aplicação em uma cópia literal da landing page Ignav.
- Não adotar visual genérico de dashboard administrativo.
- Não utilizar gradientes chamativos, glassmorphism ou sombras difusas como linguagem principal.
- Não arredondar todos os cartões e botões com raios grandes.
- Não usar vermelho como cor de fundo predominante.
- Não criar excesso de cartões, badges ou elementos decorativos.
- Não sacrificar legibilidade para reproduzir brutalismo.
- Não esconder informações importantes de preço, horário, duração ou escalas.
- Não criar layouts desktop que gerem rolagem horizontal no mobile.
- Não utilizar placeholders como substitutos de rótulos.

---

## 13. Critérios de validação visual

Uma tela estará alinhada a este documento quando:

- A identidade Ignav estiver evidente pela paleta, contraste, tipografia, bordas e sombras.
- A ação principal estiver visualmente clara.
- A hierarquia de informação permitir identificar rapidamente o conteúdo mais importante.
- A interface funcionar a partir de 320 px sem rolagem horizontal global.
- Os campos e botões forem confortáveis para toque.
- Os estados de foco, erro, carregamento e desabilitado forem perceptíveis.
- Os componentes mantiverem consistência entre páginas.
- A interface não estiver visualmente poluída.
- O estilo brutalista não prejudicar a leitura e a comparação dos voos.

---

## 14. Limites deste documento

Este documento define exclusivamente diretrizes de UX/UI e identidade visual.

Não define:

- Requisitos funcionais ou histórias de usuário.
- Regras de negócio para pesquisa ou comparação.
- Comportamento de provedores ou APIs de voos.
- Regras de autenticação, autorização ou cobrança.
- Persistência de dados.
- Arquitetura de software ou estrutura de componentes React.
- Contratos de API, endpoints ou modelo de dados.
- Regras de precificação, disponibilidade ou emissão de passagens.

Esses assuntos deverão ser documentados separadamente nas próximas etapas do projeto.

---

## 15. Referências analisadas

- Site de referência: https://ignav.com/
- Arquivo fornecido: `view-source_https___ignav.com.html`
- Captura de tela fornecida pelo usuário.

A análise do HTML confirmou, entre outros elementos, o uso dos tokens `cream`, `horizon`, `red-500`, `font-mono`, `font-bold`, bordas pretas espessas e classes de sombra `shadow-brutal`/`shadow-brutal-sm`. O valor `#F8F7F3` aparece explicitamente como `theme-color`. A família tipográfica específica e o HEX exato do token `horizon` não puderam ser confirmados no HTML recebido.
