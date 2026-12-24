import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { AlertCircle, CheckCircle2 } from 'lucide-react'
import {
  apiErrorMessage,
  changePassword,
  deleteWebPushSubscription,
  getMyItineraries,
  getWebPushPublicKey,
  getWebPushStatus,
  getRecommendationConsent,
  saveWebPushSubscription,
  updateProfile,
  updateRecommendationConsent,
  type RecommendationConsent,
  type WebPushStatus,
} from '../api/client'
import { useAuth } from '../auth'
import { SessionsCard } from '../components/account/SessionsCard'
import { MfaCard } from '../components/account/MfaCard'
import { useTranslation } from '../i18n'
import { ReviewPrompt } from '../components/content/ReviewPrompt'
import { MyReviewsCard } from '../components/account/MyReviewsCard'

export function ProfilePage() {
  const { t, locale, formatCurrency, formatDate } = useTranslation()
  const { user, setUser } = useAuth()
  const [name, setName] = useState(user?.display_name ?? '')
  const [phone, setPhone] = useState(user?.phone ?? '')
  const [password, setPassword] = useState('')
  const [currentPassword, setCurrentPassword] = useState('')
  const [trips, setTrips] = useState<
    Array<{ id: string; planned_date: string | null; status: string; estimated_cost_vnd: number }>
  >([])
  const [tripsFailed, setTripsFailed] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [savingProfile, setSavingProfile] = useState(false)
  const [savingPassword, setSavingPassword] = useState(false)
  const [recommendationConsent, setRecommendationConsent] = useState<RecommendationConsent | null>(null)
  const [loadingRecommendationConsent, setLoadingRecommendationConsent] = useState(false)
  const [savingRecommendationConsent, setSavingRecommendationConsent] = useState(false)
  const [pushStatus, setPushStatus] = useState<WebPushStatus | null>(null)
  const [pushSupported, setPushSupported] = useState(false)
  const [pushCurrentDevice, setPushCurrentDevice] = useState(false)
  const [pushBusy, setPushBusy] = useState(false)
  const [pushError, setPushError] = useState('')

  async function refreshPushStatus() {
    const status = await getWebPushStatus()
    setPushStatus(status)
    if ('serviceWorker' in navigator && 'PushManager' in window) {
      const registration = await navigator.serviceWorker.ready
      setPushCurrentDevice(Boolean(await registration.pushManager.getSubscription()))
    }
  }

  useEffect(() => {
    const supported = typeof window !== 'undefined' && 'serviceWorker' in navigator
      && 'PushManager' in window && 'Notification' in window
    setPushSupported(supported)
    if (supported) void refreshPushStatus().catch(() => undefined)
  }, [])

  function decodeVapidKey(value: string): Uint8Array {
    const padding = '='.repeat((4 - value.length % 4) % 4)
    const raw = atob(value.replace(/-/g, '+').replace(/_/g, '/') + padding)
    return Uint8Array.from(raw, (char) => char.charCodeAt(0))
  }

  function encodeVapidKey(value: ArrayBuffer): string {
    const bytes = new Uint8Array(value)
    let binary = ''
    bytes.forEach((byte) => { binary += String.fromCharCode(byte) })
    return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/g, '')
  }

  async function enablePush() {
    setPushBusy(true)
    setPushError('')
    try {
      const permission = Notification.permission === 'granted' ? 'granted' : await Notification.requestPermission()
      if (permission !== 'granted') throw new Error(locale === 'en' ? 'Notification permission was not granted.' : 'Bạn chưa cấp quyền gửi thông báo.')
      const publicKey = await getWebPushPublicKey()
      const registration = await navigator.serviceWorker.ready
      let subscription = await registration.pushManager.getSubscription()
      const existingKey = subscription?.options.applicationServerKey
      if (subscription && (!existingKey || encodeVapidKey(existingKey) !== publicKey)) {
        await deleteWebPushSubscription(subscription.endpoint).catch(() => undefined)
        await subscription.unsubscribe()
        subscription = null
      }
      subscription ??= await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: new Uint8Array(decodeVapidKey(publicKey)).buffer as ArrayBuffer })
      const payload = subscription.toJSON()
      if (!payload.endpoint || !payload.keys?.p256dh || !payload.keys.auth) throw new Error('The browser returned an incomplete push subscription.')
      await saveWebPushSubscription({ endpoint: payload.endpoint, keys: { p256dh: payload.keys.p256dh, auth: payload.keys.auth } })
      await refreshPushStatus()
    } catch (reason) {
      setPushError(reason instanceof DOMException
        ? (locale === 'en' ? 'The browser could not enable notifications. Check the permission and try again.' : 'Không thể bật thông báo trên trình duyệt. Hãy kiểm tra quyền rồi thử lại.')
        : apiErrorMessage(reason, locale))
    } finally {
      setPushBusy(false)
    }
  }

  async function disablePush() {
    setPushBusy(true)
    setPushError('')
    try {
      const registration = await navigator.serviceWorker.ready
      const subscription = await registration.pushManager.getSubscription()
      if (subscription) {
        await deleteWebPushSubscription(subscription.endpoint)
        await subscription.unsubscribe()
      }
      await refreshPushStatus()
    } catch (reason) {
      setPushError(apiErrorMessage(reason, locale))
    } finally {
      setPushBusy(false)
    }
  }

  useEffect(() => {
    if (user?.role !== 'traveler') {
      setTrips([])
      return
    }
    getMyItineraries()
      .then((rows) => { setTrips(rows); setTripsFailed(false) })
      .catch(() => { setTrips([]); setTripsFailed(true) })
  }, [user?.role])

  useEffect(() => {
    let active = true
    if (user?.role !== 'traveler') {
      setRecommendationConsent(null)
      return
    }
    setLoadingRecommendationConsent(true)
    getRecommendationConsent()
      .then((consent) => {
        if (active) setRecommendationConsent(consent)
      })
      .catch((reason: unknown) => {
        if (active) {
          setError(apiErrorMessage(reason))
          setRecommendationConsent({
            personalization_enabled: false,
            model_training_enabled: false,
            admin_history_enabled: false,
            consent_version: 'behavior-v2',
          })
        }
      })
      .finally(() => {
        if (active) setLoadingRecommendationConsent(false)
      })
    return () => { active = false }
  }, [user?.id, user?.role])

  async function save(event: FormEvent) {
    event.preventDefault()
    setError('')
    setNotice('')
    setSavingProfile(true)
    try {
      setUser(await updateProfile(name, phone || null))
      setNotice(t('profile.updateSuccess'))
    } catch (reason) {
      setError(apiErrorMessage(reason))
    } finally {
      setSavingProfile(false)
    }
  }

  async function savePassword(event: FormEvent) {
    event.preventDefault()
    setError('')
    setNotice('')
    setSavingPassword(true)
    try {
      await changePassword(currentPassword || null, password)
      setPassword('')
      setCurrentPassword('')
      setNotice(locale === 'en' ? 'Password updated successfully!' : 'Đã thay đổi mật khẩu tài khoản thành công!')
    } catch (reason) {
      setError(apiErrorMessage(reason))
    } finally {
      setSavingPassword(false)
    }
  }

  async function saveRecommendationConsent(
    changes: Partial<Pick<RecommendationConsent, 'personalization_enabled' | 'model_training_enabled' | 'admin_history_enabled'>>,
  ) {
    if (!recommendationConsent) return
    setError('')
    setNotice('')
    setSavingRecommendationConsent(true)
    try {
      const updated = await updateRecommendationConsent(
        changes.personalization_enabled ?? recommendationConsent.personalization_enabled,
        changes.model_training_enabled ?? recommendationConsent.model_training_enabled,
        changes.admin_history_enabled ?? recommendationConsent.admin_history_enabled,
      )
      setRecommendationConsent(updated)
      setNotice(locale === 'en' ? 'Recommendation data settings updated.' : 'Đã cập nhật lựa chọn dữ liệu gợi ý.')
    } catch (reason) {
      setError(apiErrorMessage(reason))
    } finally {
      setSavingRecommendationConsent(false)
    }
  }

  const roleLabels: Record<string, string> = {
    traveler: t('profile.bannerRoleTraveler'),
    provider: t('profile.bannerRoleProvider'),
    admin: t('profile.bannerRoleAdmin'),
  }

  const userInitials = (user?.display_name || user?.email || 'U').slice(0, 2).toUpperCase()

  const en = locale === 'en'
  const statusLabel = (status: string) => status === 'completed'
    ? (en ? 'Completed' : 'Đã đi')
    : status === 'confirmed' ? (en ? 'Confirmed' : 'Đã xác nhận') : (en ? 'Draft' : 'Bản nháp')

  return (
    <div className="page-wrap">
      <header className="me-head">
        <span className="map-plate" aria-hidden="true">{userInitials}</span>
        <div>
          <h1>{user?.display_name || (en ? 'User' : 'Người dùng')}</h1>
          <p>{user?.email}, {(roleLabels[user?.role || ''] || user?.role || '').toLocaleLowerCase(locale)}</p>
        </div>
      </header>

      {notice && <div className="inline-alert-3d" role="status"><CheckCircle2 size={16} /><span>{notice}</span></div>}
      {error && <div className="inline-alert-3d" role="alert"><AlertCircle size={16} /><span>{error}</span></div>}

      {user?.role === 'traveler' && (
        <section className="me-trips">
          <div className="me-trips-head">
            <h2>{t('profile.savedTrips')}</h2>
            {trips.length >= 2 && <Link to="/compare" className="btn-line">{t('nav.compare')}</Link>}
            <Link to="/planner" className="btn-mark">{t('profile.createNewTrip')}</Link>
          </div>
          {trips.length > 0 ? (
            <ul className="trip-rows">
              {trips.map((trip) => (
                <li key={trip.id}>
                  <Link to={`/itinerary/${trip.id}`}>
                    <strong>{trip.planned_date ? formatDate(trip.planned_date) : (en ? 'No date yet' : 'Chưa chọn ngày')}</strong>
                    <span>{statusLabel(trip.status)}</span>
                    <span>{formatCurrency(trip.estimated_cost_vnd)}</span>
                    <span className="trip-rows-go">{en ? 'Open' : 'Mở lịch trình'}</span>
                  </Link>
                </li>
              ))}
            </ul>
          ) : (
            <p className="me-none">{tripsFailed
              ? (en ? 'Your itineraries could not be loaded. Refresh the page to try again.' : 'Chưa tải được lịch trình. Hãy tải lại trang để thử lại.')
              : (en ? 'Itineraries you save will be listed here.' : 'Lịch trình bạn lưu sẽ nằm ở đây.')}</p>
          )}
        </section>
      )}

      <div className="set-list">
        <section className="set-block">
          <header><h2>{t('profile.personalInfoTitle')}</h2><p>{t('profile.personalInfoDesc')}</p></header>
          <form onSubmit={save} className="set-form">
            <label className="field-group-3d">
              <span>{t('profile.nameLabel')}</span>
              <input required autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} />
            </label>
            <label className="field-group-3d">
              <span>{t('profile.phoneLabel')}</span>
              <input type="tel" autoComplete="tel" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="09xx xxx xxx" />
            </label>
            <button className="btn-plate" type="submit" disabled={savingProfile}>{savingProfile ? t('profile.saving') : t('profile.saveChanges')}</button>
          </form>
        </section>

        {user?.role === 'traveler' && (
          <section className="set-block">
            <header>
              <h2>{en ? 'Recommendation data' : 'Dữ liệu gợi ý cá nhân'}</h2>
              <p>{en ? 'Choose separately how your Explore activity may be used.' : 'Bạn chọn riêng cách sử dụng hoạt động trên trang Khám phá.'}</p>
            </header>
            {loadingRecommendationConsent || !recommendationConsent ? (
              <p>{en ? 'Loading settings…' : 'Đang tải lựa chọn…'}</p>
            ) : (
              <div className="set-form">
                  <label className="set-check">
                    <input
                      type="checkbox"
                      checked={recommendationConsent.personalization_enabled}
                      disabled={savingRecommendationConsent}
                      onChange={(event) => void saveRecommendationConsent({ personalization_enabled: event.target.checked })}
                    />
                    <span>
                      <strong>{en ? 'Use my activity for personal recommendations' : 'Dùng hoạt động của tôi để cá nhân hóa gợi ý'}</strong>
                      <small>{en
                        ? 'Allow your Explore selections to shape future rankings. You can turn this off at any time.'
                        : 'Cho phép dùng các lượt bạn chọn trong Khám phá để xếp lại gợi ý. Bạn có thể tắt lựa chọn này bất cứ lúc nào.'}</small>
                    </span>
                  </label>
                  <label className="set-check">
                    <input
                      type="checkbox"
                      checked={recommendationConsent.model_training_enabled}
                      disabled={savingRecommendationConsent}
                      onChange={(event) => void saveRecommendationConsent({ model_training_enabled: event.target.checked })}
                    />
                    <span>
                      <strong>{en ? 'Allow de-identified activity for model training' : 'Cho phép dùng dữ liệu đã giảm nhận diện để huấn luyện mô hình'}</strong>
                      <small>{en
                        ? 'Eligible interaction records may be included in future recommendation-model datasets. Turning this off excludes them from future exports; earlier local exports are not changed automatically.'
                        : 'Các tương tác đủ điều kiện có thể được đưa vào tập huấn luyện mô hình gợi ý. Tắt lựa chọn này sẽ loại lịch sử khỏi lần xuất sau; file đã xuất trước đó không tự thay đổi.'}</small>
                    </span>
                  </label>
                  <label className="set-check">
                    <input
                      type="checkbox"
                      checked={recommendationConsent.admin_history_enabled}
                      disabled={savingRecommendationConsent}
                      onChange={(event) => void saveRecommendationConsent({ admin_history_enabled: event.target.checked })}
                    />
                    <span>
                      <strong>{en ? 'Allow administrators to view my Explore activity' : 'Cho phép quản trị viên xem lịch sử Khám phá của tôi'}</strong>
                      <small>{en
                        ? 'When enabled, administrators can see the experiences shown, selected, or dismissed in your Explore history. You can revoke this at any time.'
                        : 'Khi bật, quản trị viên có thể xem trải nghiệm đã hiển thị, được chọn hoặc bị bỏ qua trong Khám phá. Bạn có thể tắt quyền này bất cứ lúc nào.'}</small>
                    </span>
                  </label>
                <small>{en
                  ? 'Turn all three options off to delete interaction history kept by the app. Any previously exported local dataset must be removed separately.'
                  : 'Tắt cả ba lựa chọn sẽ xóa lịch sử tương tác còn lưu trong ứng dụng. Dataset đã xuất trước đó cần được xóa riêng.'}</small>
              </div>
            )}
          </section>
        )}

        <section className="set-block">
          <header>
            <h2>{en ? 'Booking notifications' : 'Thông báo đặt chỗ'}</h2>
            <p>{en ? 'Receive booking status updates on this device.' : 'Nhận cập nhật trạng thái đặt chỗ trên thiết bị này.'}</p>
          </header>
          <div className="set-form">
            {!pushSupported ? (
              <p>{en ? 'This browser does not support web push notifications.' : 'Trình duyệt này chưa hỗ trợ thông báo đẩy.'}</p>
            ) : !pushStatus ? (
              <p>{en ? 'Could not load notification settings. Refresh this page and try again.' : 'Chưa tải được cài đặt thông báo. Hãy tải lại trang rồi thử lại.'}</p>
            ) : !pushStatus.configured ? (
              <p>{en ? 'Notifications are not available yet.' : 'Hệ thống chưa mở thông báo đẩy.'}</p>
            ) : (
              <>
                <p>{pushCurrentDevice
                  ? (en ? `On for this device. Devices on this account: ${pushStatus.device_count ?? 1}.` : `Đang bật trên thiết bị này. Tài khoản có ${pushStatus.device_count ?? 1} thiết bị nhận thông báo.`)
                  : (en ? 'Notifications are off on this device.' : 'Thiết bị này đang tắt thông báo.')}</p>
                {pushError && <p role="alert" className="is-bad">{pushError}</p>}
                <button type="button" className="btn-line" disabled={pushBusy} onClick={() => void (pushCurrentDevice ? disablePush() : enablePush())}>
                  {pushBusy ? (en ? 'Saving…' : 'Đang cập nhật…') : pushCurrentDevice ? (en ? 'Turn off on this device' : 'Tắt trên thiết bị này') : (en ? 'Turn on notifications' : 'Bật thông báo')}
                </button>
              </>
            )}
          </div>
        </section>

        <section className="set-block">
          <header><h2>{t('profile.changePassTitle')}</h2><p>{t('profile.changePassDesc')}</p></header>
          <form onSubmit={savePassword} className="set-form">
            <label className="field-group-3d">
              <span>{t('profile.currentPassHint')}</span>
              <input type="password" autoComplete="current-password" value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} />
            </label>
            <label className="field-group-3d">
              <span>{t('profile.newPassLabel')}</span>
              <input required minLength={12} type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
            </label>
            <button className="btn-line" type="submit" disabled={savingPassword}>{savingPassword ? t('profile.saving') : t('profile.changePassTitle')}</button>
          </form>
        </section>

        <MfaCard />
        <SessionsCard />
        {user?.role === 'traveler' && <ReviewPrompt />}
        {user?.role === 'traveler' && <MyReviewsCard />}
      </div>
    </div>
  )
}
