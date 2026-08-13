import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import type { Bot } from '../api/types'

export function BotListPage() {
  const [bots, setBots] = useState<Bot[]>([])
  const [error, setError] = useState<string | null>(null)
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [busy, setBusy] = useState(false)

  async function load() {
    try {
      setBots(await api.listBots())
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load bots')
    }
  }

  useEffect(() => {
    void load()
  }, [])

  async function onCreate(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    try {
      await api.createBot({ name, description, active: true, platform_accounts: {} })
      setName('')
      setDescription('')
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Create failed')
    } finally {
      setBusy(false)
    }
  }

  async function toggleActive(bot: Bot) {
    try {
      await api.updateBot(bot.id, { active: !bot.active })
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Update failed')
    }
  }

  return (
    <section className="page">
      <header className="page-header">
        <div>
          <h1>Bots</h1>
          <p className="lede">Named agents tied to platform accounts and scheduled tasks.</p>
        </div>
      </header>

      {error && <p className="error">{error}</p>}

      <form className="create-row" onSubmit={onCreate}>
        <input
          placeholder="Bot name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          required
        />
        <input
          placeholder="Short description"
          value={description}
          onChange={(e) => setDescription(e.target.value)}
        />
        <button className="btn primary" type="submit" disabled={busy}>
          Create bot
        </button>
      </form>

      <ul className="bot-list">
        {bots.map((bot) => (
          <li key={bot.id} className="bot-row">
            <div>
              <Link to={`/bots/${bot.id}`} className="bot-name">
                {bot.name}
              </Link>
              <p className="muted">{bot.description || 'No description'}</p>
            </div>
            <div className="bot-meta">
              <span className={`pill ${bot.active ? 'on' : 'off'}`}>
                {bot.active ? 'Active' : 'Paused'}
              </span>
              <button type="button" className="btn ghost" onClick={() => void toggleActive(bot)}>
                {bot.active ? 'Pause' : 'Activate'}
              </button>
              <Link className="btn" to={`/bots/${bot.id}`}>
                Open
              </Link>
            </div>
          </li>
        ))}
        {bots.length === 0 && <li className="empty">No bots yet — create one above.</li>}
      </ul>
    </section>
  )
}
