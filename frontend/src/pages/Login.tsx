import { useEffect, useState } from 'react'
import { api, ApiError, LOGIN_NOTICE_KEY } from '../api'
import { useAuth } from '../auth'
import GoogleButton from '../components/GoogleButton'

type AuthConfig = { google_enabled: boolean; google_client_id: string | null }

const STEPS = [
  {
    title: 'Crie um radar',
    text: 'Diga de onde sai, para onde vai, as datas (pode ser um intervalo flexível) e quantas pessoas viajam.',
  },
  {
    title: 'Defina o preço que vale a pena',
    text: 'Um valor máximo, como "até R$ 2.500", ou um desconto sobre a média da rota, como "20% abaixo do normal".',
  },
  {
    title: 'Receba o aviso e compre',
    text: 'Quando aparecer uma tarifa que encaixa, chega um alerta por e-mail ou WhatsApp com o link para comprar no site de origem.',
  },
]

const BENEFITS = [
  { icon: '◎', title: 'Vigia por você, dia e noite', text: 'O radar consulta os preços sozinho a cada 6, 12 ou 24 horas. Você para de abrir site de passagem todo dia.' },
  { icon: '↘', title: 'Sabe se o preço é bom mesmo', text: 'Comparamos com o histórico da rota. "Barato" deixa de ser chute e vira número.' },
  { icon: '✉', title: 'Aviso onde você já está', text: 'E-mail e WhatsApp. Só chega mensagem quando existe uma oportunidade de verdade.' },
  { icon: '⇄', title: 'Datas flexíveis', text: 'Informe uma janela de ida e volta e o radar testa as combinações para achar o melhor dia.' },
  { icon: '▤', title: 'Gráfico de histórico', text: 'Veja como o preço da sua rota se comportou e entenda se vale comprar agora ou esperar.' },
  { icon: '☰', title: 'Do seu jeito', text: 'Só voo direto, com mala despachada, classe da cabine, adultos, crianças e bebês de colo.' },
]

const FAQ = [
  {
    q: 'O Radar vende passagens?',
    a: 'Não. O Radar encontra a oportunidade e avisa você. A compra é feita direto no site onde a tarifa foi encontrada, sem intermediário e sem taxa nossa no meio.',
  },
  {
    q: 'Preciso pagar alguma coisa?',
    a: 'Você testa grátis por 7 dias, sem cadastrar cartão: basta entrar com sua conta Google. Depois, para continuar, é só assinar o plano Pro pelo Stripe, e dá para cancelar quando quiser.',
  },
  {
    q: 'Quantos radares posso criar?',
    a: 'Cada conta pode manter até 3 radares ativos ao mesmo tempo. Pause um quando quiser e ative outro no lugar.',
  },
  {
    q: 'Com que frequência o preço é verificado?',
    a: 'Você escolhe: a cada 6, 12 ou 24 horas. Radares com datas flexíveis testam várias combinações de ida e volta em cada consulta.',
  },
  {
    q: 'Vou receber mensagem demais?',
    a: 'Não. Cada radar manda no máximo uma mensagem por consulta, com as melhores ofertas. A mesma passagem só gera novo aviso se o preço cair de novo.',
  },
  {
    q: 'Como funciona o "abaixo da média"?',
    a: 'Guardamos o histórico de preços de cada rota. Quando há dados suficientes, você pode pedir para ser avisado quando o preço ficar uma porcentagem abaixo do que costuma custar.',
  },
  {
    q: 'O preço do aviso é garantido?',
    a: 'Não podemos garantir. Tarifas aéreas mudam rápido e a disponibilidade é da companhia ou agência. Por isso o aviso chega na hora: quanto antes você abrir, maior a chance de pegar o preço.',
  },
  {
    q: 'Funciona no celular?',
    a: 'Sim. Dá para usar pelo navegador e instalar o Radar na tela inicial como um app, no Android e no iPhone.',
  },
]

export default function Login() {
  const { loginWithGoogle } = useAuth()
  const [config, setConfig] = useState<AuthConfig | null>(null)
  const [error, setError] = useState<string | null>(() => {
    const notice = sessionStorage.getItem(LOGIN_NOTICE_KEY)
    sessionStorage.removeItem(LOGIN_NOTICE_KEY)
    return notice
  })
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.get<AuthConfig>('/v1/auth/config')
      .then(setConfig)
      .catch(() => setError('Não foi possível falar com o servidor. Tente de novo em instantes.'))
  }, [])

  async function handleCredential(credential: string) {
    setBusy(true)
    setError(null)
    try {
      await loginWithGoogle(credential)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Não foi possível entrar. Tente de novo.')
    } finally {
      setBusy(false)
    }
  }

  // Função de render (não componente) para o botão do Google não ser remontado a cada render.
  function signIn(id?: string) {
    return (
      <div className="card signin-card" id={id}>
        <h2>Crie seu primeiro radar agora</h2>
        <p className="muted small">Entre com sua conta Google. Na primeira vez, sua conta é criada na hora.</p>
        {config === null && !error && <p className="muted" role="status">Carregando…</p>}
        {config && !config.google_enabled && (
          <p className="notice" role="alert">
            O login com Google ainda não foi configurado neste ambiente (falta a variável GOOGLE_CLIENT_ID).
          </p>
        )}
        {config?.google_enabled && config.google_client_id && (
          <GoogleButton clientId={config.google_client_id} onCredential={handleCredential} />
        )}
        {busy && <p className="muted" role="status">Entrando…</p>}
        {error && <p className="field-error" role="alert">{error}</p>}
        <ul className="trust-list small">
          <li>Sem cartão de crédito</li>
          <li>Pronto em 1 minuto</li>
          <li>Pause ou apague quando quiser</li>
        </ul>
      </div>
    )
  }

  return (
    <div className="landing">
      {/* Hero */}
      <section className="lp-hero" aria-labelledby="lp-title">
        <div className="lp-hero-copy">
          <p className="eyebrow">Alerta de passagem aérea</p>
          <h1 id="lp-title">Pare de caçar promoção. <span className="hl">Deixe o radar avisar você.</span></h1>
          <p className="lead">
            Diga a rota, as datas e quanto quer pagar. O Radar de Passagens vigia os preços o dia todo e manda
            um alerta no seu e-mail ou WhatsApp quando aparece a tarifa certa.
          </p>
          <ul className="check-list">
            <li>Monitoramento automático, sem você abrir site nenhum</li>
            <li>Alerta só quando o preço vale a pena</li>
            <li>Você compra direto no site de origem, sem intermediário</li>
          </ul>
        </div>
        {signIn('entrar')}
      </section>

      {/* Exemplo de radar */}
      <section className="lp-demo" aria-label="Exemplo de radar">
        <div className="demo-radar card">
          <div className="radar-top">
            <div>
              <p className="route">CNF <span aria-hidden>→</span> MCO</p>
              <p className="radar-name small">Férias em Orlando · 2 adultos</p>
            </div>
            <span className="badge badge-active">Ativo</span>
          </div>
          <dl className="radar-details">
            <div><dt>Ida</dt><dd>Janela de 7 dias</dd></div>
            <div><dt>Critério</dt><dd>Até R$ 2.500 ou 20% abaixo da média</dd></div>
            <div><dt>Frequência</dt><dd>A cada 6 horas</dd></div>
          </dl>
          <p className="demo-tag">Exemplo ilustrativo. Rota e valores fictícios.</p>
        </div>
      </section>

      {/* Problema */}
      <section className="lp-section lp-problem">
        <h2 className="lp-h2">O preço da mesma passagem muda várias vezes por semana.</h2>
        <p className="lead">
          Quem pesquisa na mão perde a hora certa: a tarifa boa aparece numa terça à noite e some antes de você
          voltar ao site. O radar não dorme e não esquece de olhar.
        </p>
      </section>

      {/* Como funciona */}
      <section className="lp-section" aria-labelledby="como">
        <p className="eyebrow">Como funciona</p>
        <h2 id="como" className="lp-h2">Três passos e você não pesquisa mais</h2>
        <ol className="steps">
          {STEPS.map((s, i) => (
            <li key={s.title} className="card step">
              <span className="step-n">{String(i + 1).padStart(2, '0')}</span>
              <h3>{s.title}</h3>
              <p className="muted">{s.text}</p>
            </li>
          ))}
        </ol>
      </section>

      {/* Benefícios */}
      <section className="lp-section" aria-labelledby="beneficios">
        <p className="eyebrow">Por que usar</p>
        <h2 id="beneficios" className="lp-h2">Tudo o que você precisa para pagar menos</h2>
        <ul className="benefits">
          {BENEFITS.map((b) => (
            <li key={b.title} className="benefit">
              <span className="benefit-icon" aria-hidden>{b.icon}</span>
              <h3>{b.title}</h3>
              <p className="muted">{b.text}</p>
            </li>
          ))}
        </ul>
      </section>

      {/* Exemplos de alerta */}
      <section className="lp-section" aria-labelledby="alertas">
        <p className="eyebrow">O aviso chega assim</p>
        <h2 id="alertas" className="lp-h2">Direto ao ponto: rota, datas, preço e o link para comprar</h2>
        <div className="alerts">
          <article className="alert alert-mail" aria-label="Exemplo de alerta por e-mail">
            <header className="alert-head">
              <span className="badge">E-mail</span>
              <span className="small muted">Radar de Passagens</span>
            </header>
            <p className="alert-subject">↘ CNF → MCO por R$ 2.190 para 2 adultos</p>
            <p className="small">Encontramos uma tarifa <strong>22% abaixo da média</strong> desta rota.</p>
            <dl className="alert-meta small">
              <div><dt>Ida</dt><dd>14/03</dd></div>
              <div><dt>Volta</dt><dd>28/03</dd></div>
              <div><dt>Escalas</dt><dd>1</dd></div>
            </dl>
            <span className="btn btn-primary btn-sm" aria-hidden>Ver oferta</span>
          </article>
          <article className="alert alert-wa" aria-label="Exemplo de alerta por WhatsApp">
            <header className="alert-head">
              <span className="badge badge-wa">WhatsApp</span>
              <span className="small muted">agora</span>
            </header>
            <div className="bubble">
              <p><strong>✈ Radar: GRU → LIS</strong></p>
              <p>R$ 3.480 ida e volta, 1 adulto, voo direto.</p>
              <p>Abaixo do seu limite de R$ 3.800.</p>
              <p className="small link-like">Toque para ver a oferta</p>
            </div>
          </article>
        </div>
        <p className="demo-tag">Exemplos ilustrativos. Rotas, datas e valores fictícios.</p>
      </section>

      {/* Comparação */}
      <section className="lp-section" aria-labelledby="comparacao">
        <h2 id="comparacao" className="lp-h2">Pesquisar na mão ou deixar o radar trabalhar?</h2>
        <div className="compare">
          <div className="card compare-col">
            <h3>Na mão</h3>
            <ul className="x-list">
              <li>Abrir vários sites todo dia</li>
              <li>Não saber se o preço está bom</li>
              <li>Perder a promoção que durou poucas horas</li>
              <li>Planilha, print e anotação espalhados</li>
            </ul>
          </div>
          <div className="card compare-col compare-win">
            <h3>Com o Radar</h3>
            <ul className="check-list">
              <li>Consultas automáticas no horário que você escolher</li>
              <li>Comparação com o histórico da rota</li>
              <li>Aviso na hora, por e-mail ou WhatsApp</li>
              <li>Tudo num painel só, com gráfico de preços</li>
            </ul>
          </div>
        </div>
      </section>

      {/* Urgência honesta */}
      <section className="lp-urgency" aria-labelledby="urgencia">
        <div>
          <p className="eyebrow eyebrow-light">Fase de lançamento</p>
          <h2 id="urgencia" className="lp-h2">Cada dia sem radar é um dia de preço que você não viu.</h2>
          <p>
            As tarifas mais baratas costumam durar pouco. Crie seu radar hoje e ele já começa a montar o histórico
            da sua rota a partir da primeira consulta. Até 3 radares ativos por conta.
          </p>
        </div>
        <a href="#entrar" className="btn btn-primary">Quero meu radar</a>
      </section>

      {/* FAQ */}
      <section className="lp-section" aria-labelledby="faq">
        <p className="eyebrow">Dúvidas</p>
        <h2 id="faq" className="lp-h2">Perguntas frequentes</h2>
        <div className="faq">
          {FAQ.map((f) => (
            <details key={f.q}>
              <summary>{f.q}</summary>
              <p className="muted">{f.a}</p>
            </details>
          ))}
        </div>
      </section>

      {/* CTA final */}
      <section className="lp-final" aria-labelledby="final">
        <div>
          <h2 id="final" className="lp-h2">Sua próxima viagem pode custar menos.</h2>
          <p className="lead">Leva um minuto para criar o radar. Depois é só esperar o aviso.</p>
        </div>
        {signIn()}
      </section>

      <footer className="lp-footer small muted">
        <p>Radar de Passagens. Monitoramos preços e avisamos você; a compra é feita no site de origem da tarifa.</p>
        <p>Preços e disponibilidade são definidos pelas companhias e agências e podem mudar a qualquer momento.</p>
      </footer>
    </div>
  )
}
