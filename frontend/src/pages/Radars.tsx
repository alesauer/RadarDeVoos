import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { api, ApiError } from '../api'
import { formatDateTime, formatWindow, passengers, priceCriteria } from '../format'
import type { Radar, RadarList } from '../types'

export default function Radars() {
  const [data, setData] = useState<RadarList | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busyId, setBusyId] = useState<number | null>(null)
  const location = useLocation()
  const flash = (location.state as { flash?: string } | null)?.flash

  const load = useCallback(() => {
    api.get<RadarList>('/v1/radars')
      .then((d) => { setData(d); setError(null) })
      .catch((e) => setError(e instanceof ApiError ? e.message : 'Erro ao carregar seus radares.'))
  }, [])

  useEffect(load, [load])

  async function act(radar: Radar, action: 'pause' | 'activate' | 'delete') {
    if (action === 'delete' && !window.confirm(`Excluir o radar ${radar.origin} → ${radar.destination}? Isso não pode ser desfeito.`)) return
    setBusyId(radar.id)
    setError(null)
    try {
      if (action === 'delete') await api.del(`/v1/radars/${radar.id}`)
      else await api.post(`/v1/radars/${radar.id}/${action}`)
      load()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Não foi possível concluir a ação.')
    } finally {
      setBusyId(null)
    }
  }

  if (!data) {
    return error ? <p className="notice" role="alert">{error}</p> : <p className="muted" role="status">Carregando seus radares…</p>
  }

  const { radars, summary, limits } = data
  const atLimit = summary.active >= limits.max_active

  return (
    <section>
      <div className="page-head">
        <h1>Meus radares</h1>
        <Link to="/radares/novo" className="btn btn-primary">Novo radar</Link>
      </div>

      <dl className="stats">
        <div><dt>Ativos</dt><dd>{summary.active}<small> de {limits.max_active}</small></dd></div>
        <div><dt>Pausados</dt><dd>{summary.paused}</dd></div>
        <div><dt>Oportunidades</dt><dd>0</dd></div>
      </dl>

      {flash && <p className="notice notice-ok" role="status">{flash}</p>}
      {error && <p className="notice" role="alert">{error}</p>}
      {atLimit && (
        <p className="notice">
          Você está no limite de {limits.max_active} radares ativos. Novos radares podem ser salvos pausados.
        </p>
      )}

      {radars.length === 0 ? (
        <div className="card empty">
          <h2>Nenhum radar ainda</h2>
          <p className="muted">Cadastre uma rota, as datas e o preço que você quer pagar. A gente avisa quando encontrar.</p>
          <Link to="/radares/novo" className="btn btn-primary">Criar meu primeiro radar</Link>
        </div>
      ) : (
        <ul className="radar-list">
          {radars.map((r) => (
            <li key={r.id} className={`card radar-card ${r.status === 'paused' ? 'is-paused' : ''}`}>
              <div className="radar-top">
                <div>
                  <p className="route"><span>{r.origin}</span> <span aria-hidden>{r.trip_type === 'round_trip' ? '⇄' : '→'}</span><span className="sr-only">para</span> <span>{r.destination}</span></p>
                  {r.name && <p className="radar-name">{r.name}</p>}
                </div>
                <span className={`badge badge-${r.status}`}>{r.status === 'active' ? 'Ativo' : 'Pausado'}</span>
              </div>
              <dl className="radar-details">
                <div><dt>Ida</dt><dd>{formatWindow(r.departure_start, r.departure_end)}</dd></div>
                {r.trip_type === 'round_trip' && r.return_start && (
                  <div><dt>Volta</dt><dd>{formatWindow(r.return_start, r.return_end)}</dd></div>
                )}
                <div><dt>Passageiros</dt><dd>{passengers(r)}</dd></div>
                <div><dt>Preço</dt><dd>{priceCriteria(r)}</dd></div>
                <div><dt>Frequência</dt><dd>a cada {r.frequency_hours}h</dd></div>
                <div>
                  <dt>Última consulta</dt>
                  <dd>{r.last_run_at ? formatDateTime(r.last_run_at) : r.status === 'active' ? 'Aguardando a primeira' : '—'}</dd>
                </div>
              </dl>
              <div className="radar-actions">
                <Link to={`/radares/${r.id}/editar`} className="btn btn-secondary btn-sm">Editar</Link>
                {r.status === 'active' ? (
                  <button type="button" className="btn btn-secondary btn-sm" disabled={busyId === r.id} onClick={() => act(r, 'pause')}>Pausar</button>
                ) : (
                  <button type="button" className="btn btn-secondary btn-sm" disabled={busyId === r.id || atLimit} onClick={() => act(r, 'activate')} title={atLimit ? 'Pause outro radar para ativar este' : undefined}>Ativar</button>
                )}
                <button type="button" className="btn btn-link btn-sm" disabled={busyId === r.id} onClick={() => act(r, 'delete')}>Excluir</button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
