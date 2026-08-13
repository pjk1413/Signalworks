import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { ActionLogEntry, Bot } from '../api/types'

function todayUtc() {
  return new Date().toISOString().slice(0, 10)
}

export function ActionLogPage() {
  const [bots, setBots] = useState<Bot[]>([])
  const [botId, setBotId] = useState('')
  const [date, setDate] = useState(todayUtc())
  const [entries, setEntries] = useState<ActionLogEntry[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    void (async () => {
      try {
        const list = await api.listBots()
        setBots(list)
        if (list[0]) setBotId(list[0].id)
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load bots')
      }
    })()
  }, [])

  useEffect(() => {
    if (!botId) return
    void (async () => {
      try {
        setEntries(await api.actionLog(botId, date || undefined))
        setError(null)
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load log')
      }
    })()
  }, [botId, date])

  return (
    <section className="page">
      <header className="page-header">
        <div>
          <h1>Daily action log</h1>
          <p className="lede">What each bot saw and proposed — runs, observations, and actions.</p>
        </div>
      </header>

      <div className="filters">
        <label>
          Bot
          <select value={botId} onChange={(e) => setBotId(e.target.value)}>
            {bots.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Date (UTC)
          <input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
        </label>
      </div>

      {error && <p className="error">{error}</p>}

      <ol className="log-list">
        {entries.map((entry) => (
          <li key={`${entry.kind}-${entry.id}`} className={`log-item kind-${entry.kind}`}>
            <div className="log-meta">
              <span className="pill soft">{entry.kind.replace('_', ' ')}</span>
              <time>{entry.timestamp ? new Date(entry.timestamp).toLocaleString() : '—'}</time>
            </div>
            <p className="log-summary">{entry.summary}</p>
            <details>
              <summary>Details</summary>
              <pre className="payload">{JSON.stringify(entry.data, null, 2)}</pre>
            </details>
          </li>
        ))}
        {botId && entries.length === 0 && <li className="empty">Nothing logged for this bot/date.</li>}
        {!botId && <li className="empty">Select a bot to view its log.</li>}
      </ol>
    </section>
  )
}
