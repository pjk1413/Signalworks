import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, getStoredCredentials } from '../api/client'
import type { Bot, ProposedAction } from '../api/types'

export function ApprovalQueuePage() {
  const [actions, setActions] = useState<ProposedAction[]>([])
  const [bots, setBots] = useState<Record<string, Bot>>({})
  const [error, setError] = useState<string | null>(null)
  const [busyId, setBusyId] = useState<string | null>(null)

  async function load() {
    try {
      const [pending, botList] = await Promise.all([
        api.listProposedActions('pending'),
        api.listBots(),
      ])
      setActions(pending)
      setBots(Object.fromEntries(botList.map((b) => [b.id, b])))
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load queue')
    }
  }

  useEffect(() => {
    void load()
  }, [])

  const reviewer = getStoredCredentials()?.username || 'admin'

  async function approve(id: string) {
    setBusyId(id)
    try {
      await api.approveAction(id, reviewer)
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Approve failed')
    } finally {
      setBusyId(null)
    }
  }

  async function reject(id: string) {
    setBusyId(id)
    try {
      await api.rejectAction(id, reviewer)
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Reject failed')
    } finally {
      setBusyId(null)
    }
  }

  return (
    <section className="page">
      <header className="page-header">
        <div>
          <h1>Approval queue</h1>
          <p className="lede">Every write waits here. Nothing reaches a live account until you approve.</p>
        </div>
        <button type="button" className="btn ghost" onClick={() => void load()}>
          Refresh
        </button>
      </header>

      {error && <p className="error">{error}</p>}

      <ul className="action-queue">
        {actions.map((action) => (
          <li key={action.id} className="action-item">
            <div className="action-head">
              <div>
                <p className="action-type">
                  {action.platform} · {action.action_type}
                </p>
                <p className="muted">
                  Bot{' '}
                  <Link to={`/bots/${action.bot_id}`}>{bots[action.bot_id]?.name ?? action.bot_id}</Link>
                  {action.created_at ? ` · ${new Date(action.created_at).toLocaleString()}` : ''}
                </p>
              </div>
              <div className="header-actions">
                <button
                  type="button"
                  className="btn ghost danger"
                  disabled={busyId === action.id}
                  onClick={() => void reject(action.id)}
                >
                  Reject
                </button>
                <button
                  type="button"
                  className="btn primary"
                  disabled={busyId === action.id}
                  onClick={() => void approve(action.id)}
                >
                  Approve
                </button>
              </div>
            </div>
            <pre className="payload">{JSON.stringify(action.payload, null, 2)}</pre>
          </li>
        ))}
        {actions.length === 0 && <li className="empty">Queue is clear — no pending actions.</li>}
      </ul>
    </section>
  )
}
