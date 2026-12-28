import { useState, type FormEvent, type ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { AlertCircle, CheckCircle2 } from 'lucide-react'
import { apiErrorMessage, forgotPassword, resetPassword } from '../api/client'
import { useAuth } from '../auth'
import { LivingPhoto } from '../components/cinema/LivingPhoto'
import { useTranslation } from '../i18n'

function Shell({ title, lead, children }: { title: string; lead?: string; children: ReactNode }) {
  return (
    <div className="auth-page-container">
      <div className="auth-card-wrapper">
        <div className="auth-brand-header">
          <h1 className="auth-heading">{title}</h1>
          {lead && <p className="auth-subtext">{lead}</p>}
        </div>
        {children}
      </div>
      <LivingPhoto src="/cinema/river.webp" water={.71} lights={.9} focus={[.36, .6]} />
    </div>
  )
}

function Alert({ children, ok = false }: { children: ReactNode; ok?: boolean }) {
  return (
    <div className={ok ? 'inline-alert-3d alert-success' : 'auth-alert-banner'} role={ok ? 'status' : 'alert'}>
      {ok ? <CheckCircle2 size={16} className="text-emerald flex-shrink-0" /> : <AlertCircle size={16} className="text-amber flex-shrink-0" />}
      <span>{children}</span>
    </div>
  )
}

export function ForgotPasswordPage() {
  const { t } = useTranslation()
  const [email, setEmail] = useState('')
  const [busy, setBusy] = useState(false)
  const [sent, setSent] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await forgotPassword(email.trim())
      setSent(true) // identical outcome whether or not the account exists
    } catch (reason) {
      setError(apiErrorMessage(reason))
    } finally {
      setBusy(false)
    }
  }

  if (sent) {
    return (
      <Shell title={t('recovery.sentTitle')}>
        <Alert ok>{t('recovery.sentBody')}</Alert>
        <Link className="btn-auth-submit" to="/login" style={{ textDecoration: 'none', marginTop: 16 }}>
          <span>{t('recovery.backToLogin')}</span>
        </Link>
      </Shell>
    )
  }

  return (
    <Shell title={t('recovery.forgotTitle')} lead={t('recovery.forgotLead')}>
      {error && <Alert>{error}</Alert>}
      <form onSubmit={submit} className="auth-form-body">
        <div className="auth-field-group">
          <label htmlFor="forgot-email">Email</label>
          <div className="auth-input-shell">
            <input id="forgot-email" type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
        </div>
        <button className="btn-auth-submit" type="submit" disabled={busy}>
          <span>{t('recovery.sendLink')}</span>
        </button>
      </form>
      <p className="auth-hint-text" style={{ textAlign: 'center', marginTop: 16 }}>
        <Link to="/login">{t('recovery.backToLogin')}</Link>
      </p>
    </Shell>
  )
}

export function ResetPasswordPage() {
  const { t } = useTranslation()
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(false)
  const [error, setError] = useState('')
  const { setUser } = useAuth()

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await resetPassword(token, password)
      setUser(null) // every session of this account was just revoked
      setDone(true)
    } catch (reason) {
      setError(apiErrorMessage(reason))
    } finally {
      setBusy(false)
    }
  }

  if (!token) {
    return (
      <Shell title={t('recovery.resetTitle')}>
        <Alert>{t('recovery.missingToken')}</Alert>
        <Link className="btn-auth-submit" to="/forgot-password" style={{ textDecoration: 'none', marginTop: 16 }}>
          <span>{t('recovery.requestNew')}</span>
        </Link>
      </Shell>
    )
  }

  if (done) {
    return (
      <Shell title={t('recovery.resetTitle')}>
        <Alert ok>{t('recovery.resetDone')}</Alert>
        <Link className="btn-auth-submit" to="/login" style={{ textDecoration: 'none', marginTop: 16 }}>
          <span>{t('recovery.backToLogin')}</span>
        </Link>
      </Shell>
    )
  }

  return (
    <Shell title={t('recovery.resetTitle')} lead={t('recovery.resetLead')}>
      {error && <Alert>{error}</Alert>}
      <form onSubmit={submit} className="auth-form-body">
        <div className="auth-field-group">
          <div className="field-label-split">
            <label htmlFor="reset-password">{t('recovery.newPassword')}</label>
            <span className="auth-hint-text">{t('auth.passMin12')}</span>
          </div>
          <div className="auth-input-shell">
            <input id="reset-password" type="password" required minLength={12} autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
          </div>
        </div>
        <button className="btn-auth-submit" type="submit" disabled={busy}>
          <span>{t('recovery.resetBtn')}</span>
        </button>
      </form>
    </Shell>
  )
}
