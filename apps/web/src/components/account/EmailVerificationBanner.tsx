import { useState } from 'react'
import { apiErrorMessage, resendVerification } from '../../api/client'
import { useAuth } from '../../auth'
import { useTranslation } from '../../i18n'

/** Shown to signed-in travelers whose email is not verified yet: booking and payment are blocked until it is. */
export function EmailVerificationBanner() {
  const { t } = useTranslation()
  const { user, refresh } = useAuth()
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)

  if (!user || user.role !== 'traveler' || user.email_verified_at) return null

  async function resend() {
    setBusy(true)
    try {
      const result = await resendVerification()
      if (result.already_verified) {
        setMessage(t('verify.already'))
        await refresh()
      } else {
        setMessage(t('verify.resent'))
      }
    } catch (reason) {
      setMessage(apiErrorMessage(reason))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="verify-bar" role="status">
      <span>{message || t('verify.banner')}</span>
      <button type="button" className="btn-line" disabled={busy} onClick={() => void resend()}>
        {t('verify.resend')}
      </button>
    </div>
  )
}
