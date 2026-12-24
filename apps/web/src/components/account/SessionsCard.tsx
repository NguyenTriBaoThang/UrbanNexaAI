import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AlertCircle } from 'lucide-react'
import { apiErrorMessage, listSessions, logoutAllDevices, revokeSession } from '../../api/client'
import { useAuth } from '../../auth'
import { useTranslation } from '../../i18n'
import type { SessionInfo } from '../../types'

/** Short, readable device label from a User-Agent string (never trust or render it as HTML). */
function deviceLabel(agent: string | null, fallback: string): string {
  if (!agent) return fallback
  const browser = /Edg\//.test(agent) ? 'Edge' : /Chrome\//.test(agent) ? 'Chrome' : /Firefox\//.test(agent) ? 'Firefox' : /Safari\//.test(agent) ? 'Safari' : ''
  const os = /Windows/.test(agent) ? 'Windows' : /Android/.test(agent) ? 'Android' : /iPhone|iPad/.test(agent) ? 'iOS' : /Mac OS X/.test(agent) ? 'macOS' : /Linux/.test(agent) ? 'Linux' : ''
  return [browser, os].filter(Boolean).join(', ') || fallback
}

export function SessionsCard() {
  const { t, locale } = useTranslation()
  const { setUser } = useAuth()
  const navigate = useNavigate()
  const [sessions, setSessions] = useState<SessionInfo[] | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try {
      setSessions(await listSessions())
    } catch (reason) {
      setError(apiErrorMessage(reason))
    }
  }, [])
  useEffect(() => { void load() }, [load])

  const endedHere = () => {
    setUser(null)
    navigate('/login', { replace: true })
  }

  async function remove(session: SessionInfo) {
    setBusy(true)
    setError('')
    try {
      await revokeSession(session.id)
      if (session.current) endedHere()
      else await load()
    } catch (reason) {
      setError(apiErrorMessage(reason))
    } finally {
      setBusy(false)
    }
  }

  async function removeAll() {
    setBusy(true)
    setError('')
    try {
      await logoutAllDevices()
      endedHere()
    } catch (reason) {
      setError(apiErrorMessage(reason))
      setBusy(false)
    }
  }

  const when = (value: string | null) => (value ? new Date(value).toLocaleString(locale === 'en' ? 'en-US' : 'vi-VN') : '—')

  return (
    <section className="set-block">
      <header><h2>{t('sessions.title')}</h2><p>{t('sessions.desc')}</p></header>
      <div className="set-form">
      {error && (
        <div className="inline-alert-3d" role="alert">
          <AlertCircle size={16} />
          <span>{error}</span>
        </div>
      )}
      {sessions && sessions.length === 0 && <p>{t('sessions.empty')}</p>}
      <ul className="set-rows">
        {(sessions ?? []).map((session) => (
          <li key={session.id}>
            <div>
              <strong>{deviceLabel(session.user_agent, t('sessions.unknownDevice'))}</strong>
              {session.current && <span className="is-good">{t('sessions.current')}</span>}
              <small>{t('sessions.lastUsed')}: {when(session.last_used_at)}{session.ip && `, IP ${session.ip}`}</small>
            </div>
            <button type="button" className="btn-line" disabled={busy} onClick={() => void remove(session)}>
              {t('sessions.revoke')}
            </button>
          </li>
        ))}
      </ul>
      {sessions && sessions.length > 0 && (
        <button type="button" className="btn-line" disabled={busy} onClick={() => void removeAll()}>
          {t('sessions.revokeAll')}
        </button>
      )}
      </div>
    </section>
  )
}
