import { Fragment, useEffect, useMemo, useState } from 'react'
import { Car, Footprints } from 'lucide-react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { apiErrorMessage, getSharedItinerary, claimTicket } from '../api/client'
import { useAuth } from '../auth'
import { MapAdapter, type MapPoint, type MapRoute } from '../components/map/MapAdapter'
import { priceText, tripTotal, trustText } from '../components/trip/stopFacts'
import { useTranslation } from '../i18n'
import type { Itinerary } from '../types'

export function SharedItineraryPage() {
  const { token: rawToken = '' } = useParams()
  const token = rawToken.split('[')[0].split('(')[0].replace(/[\]\)]+$/, '').trim()

  const { user, setUser, refresh } = useAuth()
  const { t, locale, formatDate, formatTime, formatDistance, formatDuration } = useTranslation()
  const [searchParams] = useSearchParams()
  const claimToken = searchParams.get('claim') ?? ''
  const [itinerary, setItinerary] = useState<Itinerary | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [selectedStopId, setSelectedStopId] = useState<string | undefined>()

  // Claim form state
  const [claimEmail, setClaimEmail] = useState(user?.email ?? '')
  const [claimPassword, setClaimPassword] = useState('')
  const [claimName, setClaimName] = useState(user?.display_name ?? '')
  const [claimLoading, setClaimLoading] = useState(false)
  const [claimSuccess, setClaimSuccess] = useState(false)
  const [claimError, setClaimError] = useState('')
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    setLoading(true)
    getSharedItinerary(token)
      .then((data) => {
        setItinerary(data)
        setError('')
      })
      .catch(() => {
        setError(t('shared.notFoundDesc'))
      })
      .finally(() => {
        setLoading(false)
      })
  }, [token, t])

  const handleCopyLink = () => {
    navigator.clipboard.writeText(window.location.href)
    setCopied(true)
    setTimeout(() => setCopied(false), 2500)
  }

  const handleClaim = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!claimEmail || !claimPassword) {
      setClaimError(t('shared.errorEmptyFields'))
      return
    }
    if (!claimToken) {
      setClaimError(t('shared.errorInvalidToken'))
      return
    }
    if (claimPassword.length < 12) {
      setClaimError(t('shared.errorPasswordLength'))
      return
    }

    try {
      setClaimLoading(true)
      setClaimError('')
      const claimedUser = await claimTicket({
        claim_token: claimToken,
        email: claimEmail,
        password: claimPassword,
        display_name: claimName || undefined,
      })
      setUser(claimedUser)
      await refresh()
      setClaimSuccess(true)
    } catch (err) {
      setClaimError(apiErrorMessage(err))
    } finally {
      setClaimLoading(false)
    }
  }

  const mapPoints: MapPoint[] = useMemo(() => {
    if (!itinerary?.stops) return []
    return itinerary.stops
      .filter((s) => s.poi && s.poi.latitude && s.poi.longitude)
      .map((s, idx) => ({
        id: s.id || `stop-${idx}`,
        latitude: s.poi.latitude,
        longitude: s.poi.longitude,
        name: s.name,
        category: s.category || s.poi.category,
        number: s.position || idx + 1,
      }))
  }, [itinerary])

  const mapRoutes: MapRoute[] = useMemo(() => (itinerary?.routes ?? [])
    .filter((r) => r.geometry && r.geometry.length > 1)
    .map((r, i) => ({ id: `route-${i}`, coordinates: r.geometry! })), [itinerary])

  const tr = (vi: string, en: string) => (locale === 'en' ? en : vi)

  if (loading) {
    return <div className="page-wrap" role="status" aria-label={tr('Đang tải lịch trình', 'Loading itinerary')}><div className="nx-skeleton trip-sign-load" /></div>
  }

  if (error || !itinerary) {
    return (
      <div className="page-wrap">
        <div className="places-empty-box" role="alert">
          <h1>{t('shared.notFound')}</h1>
          <p>{t('shared.notFoundDesc')}</p>
          <Link to="/planner" className="btn-plate">{t('shared.designNewTrip')}</Link>
        </div>
      </div>
    )
  }

  const startAt = itinerary.start_at || itinerary.stops[0]?.start_at
  const tentative = itinerary.feasibility_status === 'tentative'

  return (
    <div className="page-wrap trip-page">
      <div className="trip-actions">
        <p>{t('shared.passTitle')}, {t('shared.passCode', { token })}</p>
        <button type="button" className="btn-plate btn-sm" onClick={handleCopyLink}>{copied ? t('shared.copiedPass') : t('shared.sharePass')}</button>
      </div>

      <header className="trip-sign">
        <h1>{startAt ? formatDate(startAt, { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'Asia/Ho_Chi_Minh' }) : t('shared.passTitle')}</h1>
        <dl>
          {startAt && <div><dt>{t('shared.startTime')}</dt><dd>{formatTime(startAt)}</dd></div>}
          <div><dt>{t('shared.stops')}</dt><dd>{itinerary.stops.length}</dd></div>
          <div><dt>{tr('Phút di chuyển', 'Minutes on the road')}</dt><dd>{itinerary.total_travel_min}</dd></div>
          <div><dt>{t('shared.budgetEstimate')}</dt><dd>{tripTotal(itinerary, locale)}</dd></div>
        </dl>
      </header>
      {(tentative || itinerary.stops.every((stop) => stop.hours_known)) && <p className={`trip-state ${tentative ? 'is-warn' : ''}`}>{tentative ? t('itinerary.feasibilityTentative') : t('itinerary.feasibilityHigh')}.</p>}

      {claimToken && !claimSuccess ? (
        <form onSubmit={handleClaim} className="trip-claim">
          <h2>{t('shared.saveToAccount')}</h2>
          <p>{t('shared.saveToAccountDesc')}</p>
          {claimError && <p className="form-alert-3d" role="alert">{claimError}</p>}
          <label>{t('shared.email')}
            <input type="email" autoComplete="email" required value={claimEmail} onChange={(e) => setClaimEmail(e.target.value)} />
          </label>
          <label>{t('shared.password')}
            <input type="password" autoComplete="current-password" required minLength={12} value={claimPassword} onChange={(e) => setClaimPassword(e.target.value)} />
          </label>
          <label>{t('shared.nameOptional')}
            <input type="text" autoComplete="name" value={claimName} onChange={(e) => setClaimName(e.target.value)} />
          </label>
          <button type="submit" className="btn-mark" disabled={claimLoading}>{claimLoading ? t('shared.savingAccount') : t('shared.savePassBtn')}</button>
        </form>
      ) : claimSuccess ? (
        <p className="inline-alert-3d" role="status">
          <span>{t('shared.linkedNotice', { user: user?.display_name || user?.email || '' })}. {t('shared.manageAnytime')} <Link to="/history">{t('shared.viewMyTrips')}</Link></span>
        </p>
      ) : null}

      <div className="trip-split">
        <ol className="trip-line" aria-label={t('shared.stopDetails')}>
          {itinerary.stops.map((stop, index) => {
            const stopId = stop.id || `stop-${index}`
            const leg = index > 0 ? itinerary.routes?.find((route) => route.to_stop_id === stop.id && route.from_stop_id === itinerary.stops[index - 1].id) : undefined
            const active = selectedStopId === stopId
            return (
              <Fragment key={stopId}>
                {leg && <li className="trip-leg">
                  {leg.mode === 'walking' ? <Footprints size={17} aria-hidden="true" /> : <Car size={17} aria-hidden="true" />}
                  <span>{formatDuration(leg.duration_min)}, {formatDistance(leg.distance_m)}</span>
                </li>}
                <li className={`trip-stop ${active ? 'is-active' : ''}`}>
                  <span className={`map-plate ${active ? 'is-active' : ''}`}>{stop.position || index + 1}</span>
                  <p className="trip-time"><time>{formatTime(stop.start_at)}</time> {tr('đến', 'to')} <time>{formatTime(stop.end_at)}</time></p>
                  <h2><button type="button" aria-pressed={active} onClick={() => setSelectedStopId(stopId)}>{stop.name}</button></h2>
                  {stop.poi?.address && <p>{stop.poi.address}</p>}
                  <p className="trip-facts">
                    <strong>{priceText(stop, itinerary.group_size, locale)}</strong>
                    <span>{trustText(stop, locale)}</span>
                    <span>{formatDuration(stop.duration_min)} {tr('tại chỗ', 'here')}</span>
                  </p>
                  {!stop.hours_known && <p className="is-warn">{t('itinerary.hoursUnknown')}</p>}
                </li>
              </Fragment>
            )
          })}
        </ol>
        <section className="trip-map" aria-label={tr('Bản đồ lộ trình', 'Route map')}>
          <MapAdapter points={mapPoints} routes={mapRoutes} selectedId={selectedStopId} onSelect={setSelectedStopId} />
        </section>
      </div>
    </div>
  )
}
