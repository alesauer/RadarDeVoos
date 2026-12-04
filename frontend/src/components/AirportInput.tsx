import { useEffect, useId, useRef, useState } from 'react'
import { api } from '../api'

export type Airport = { code: string; name: string; city?: string | null; country?: string | null }

type Props = {
  label: string
  value: string
  onChange: (iata: string) => void
  error?: string
  placeholder?: string
  name?: string
  /** Chamado quando a pessoa escolhe um aeroporto da lista (traz a cidade). */
  onPick?: (airport: Airport) => void
}

// Enquanto a busca de aeroportos estiver indisponível, o campo aceita o código IATA digitado.
let searchAvailable = true

export default function AirportInput({ label, value, onChange, error, placeholder, name, onPick }: Props) {
  const id = useId()
  const [text, setText] = useState(value)
  const [options, setOptions] = useState<Airport[]>([])
  const [open, setOpen] = useState(false)
  const timer = useRef<number>(undefined)

  useEffect(() => { setText(value) }, [value])

  function handleInput(raw: string) {
    setText(raw)
    const code = raw.trim().toUpperCase()
    onChange(/^[A-Z]{3}$/.test(code) ? code : raw.trim())
    window.clearTimeout(timer.current)
    if (!searchAvailable || raw.trim().length < 2) {
      setOptions([])
      return
    }
    timer.current = window.setTimeout(() => {
      api
        .get<{ airports: Airport[] }>(`/v1/airports?q=${encodeURIComponent(raw.trim())}`)
        .then((r) => {
          setOptions(r.airports)
          setOpen(true)
        })
        .catch((e) => {
          if (e.status === 503) searchAvailable = false
          setOptions([])
        })
    }, 250)
  }

  function pick(a: Airport) {
    setText(a.code)
    onChange(a.code)
    onPick?.(a)
    setOpen(false)
  }

  return (
    <div className="field airport-field">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        name={name}
        value={text}
        onChange={(e) => handleInput(e.target.value)}
        onBlur={() => window.setTimeout(() => setOpen(false), 150)}
        onFocus={() => options.length && setOpen(true)}
        placeholder={placeholder}
        autoComplete="off"
        autoCapitalize="characters"
        aria-invalid={Boolean(error)}
        aria-describedby={error ? `${id}-err` : undefined}
      />
      {open && options.length > 0 && (
        <ul className="suggestions" role="listbox">
          {options.map((a) => (
            <li key={a.code}>
              <button type="button" onMouseDown={(e) => e.preventDefault()} onClick={() => pick(a)}>
                <strong>{a.code}</strong> {a.city ? `${a.city} · ` : ''}{a.name}
              </button>
            </li>
          ))}
        </ul>
      )}
      {error && <p id={`${id}-err`} className="field-error">{error}</p>}
    </div>
  )
}
