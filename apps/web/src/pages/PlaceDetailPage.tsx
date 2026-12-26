import { useEffect, useState, type ReactNode } from 'react'
import { ArrowLeft, Box, ShieldCheck, Users } from 'lucide-react'
import { categoryHue, categoryIcon } from '../categories'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { getPOI } from '../api/client'
import { useEntityView } from '../analytics'
import { Walkthrough3D } from '../components/3d/Walkthrough3D'
import { resolveInteriorSceneForPOI } from '../components/3d/interiorRegistry'
import { PlaceInsight } from '../components/PlaceInsight'
import { useTranslation } from '../i18n'
import { ownText } from '../insightLabels'
import type { POIDetail, SourcePhoto } from '../types'

function textValue(value: unknown): string {
  return typeof value === 'string' ? value.trim() : ''
}

function hoursText(value: unknown): string {
  let parsed = value
  if (typeof value === 'string') {
    try { parsed = JSON.parse(value) } catch { return value }
  }
  if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
    const hours = parsed as Record<string, unknown>
    return [textValue(hours.days), [textValue(hours.open), textValue(hours.close)].filter(Boolean).join('–')].filter(Boolean).join(', ')
  }
  return textValue(parsed)
}

function externalUrl(value?: string | null): string | null {
  if (!value) return null
  try {
    const url = new URL(/^[a-z][a-z0-9+.-]*:\/\//i.test(value) ? value : `https://${value}`)
    return ['https:', 'http:'].includes(url.protocol) ? url.toString() : null
  } catch {
    return null
  }
}

export function PlaceDetailPage() {
  const { placeId: id = '' } = useParams()
  const [searchParams, setSearchParams] = useSearchParams()
  const { t, locale, formatCurrency, formatDateTime } = useTranslation()
  const isVi = locale === 'vi'
  const slotTime = new Intl.DateTimeFormat(isVi ? 'vi-VN' : 'en-GB', {
    timeZone: 'Asia/Ho_Chi_Minh', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit',
  })
  const [place, setPlace] = useState<POIDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [copied, setCopied] = useState(false)
  const [heroImgFailed, setHeroImgFailed] = useState(false)
  const [interiorOpen, setInteriorOpen] = useState(() => searchParams.get('interior') === '1')

  const unavailable = t('placeDetail.unavailable')

  useEffect(() => {
    let active = true
    setLoading(true)
    setError('')
    setHeroImgFailed(false)
    getPOI(id)
      .then((data) => { if (active) setPlace(data) })
      .catch(() => { if (active) setError(t('placeDetail.notFound')) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [id, t])

  useEffect(() => {
    if (searchParams.get('interior') === '1') {
      setInteriorOpen(true)
    }
  }, [searchParams])

  useEntityView(place && place.id === id ? { entity_type: 'poi', entity_id: place.id } : null)

  const copyAddress = () => {
    if (place?.address) {
      void navigator.clipboard.writeText(place.address)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    }
  }

  if (loading) {
    return (
      <div className="page-wrap" role="status" aria-label={t('placeDetail.loading')}>
        <div className="nx-skeleton place-shot" />
      </div>
    )
  }

  if (error || !place) {
    return (
      <div className="page-wrap">
        <div className="places-empty-box" role="alert">
          <h3>{error || t('placeDetail.noData')}</h3>
          <Link className="btn-plate" to="/places">{t('placeDetail.backToPlaces')}</Link>
        </div>
      </div>
    )
  }

  const details = place.details || {}
  const rawCandidate = details.source_candidate
  const sourceCandidate = rawCandidate && typeof rawCandidate === 'object'
    ? rawCandidate as Record<string, unknown>
    : null
  const candidateSourceUrl = typeof sourceCandidate?.source_url === 'string'
    ? externalUrl(sourceCandidate.source_url)
    : null
  const rawSourceFields = sourceCandidate?.source_fields
  const sourceFields = rawSourceFields && typeof rawSourceFields === 'object'
    ? rawSourceFields as Record<string, unknown>
    : null
  const sourceDescription = typeof sourceFields?.description === 'string' ? sourceFields.description : ''
  const sourceAddress = typeof sourceFields?.address === 'string' ? sourceFields.address : ''
  const sourceNote = typeof sourceFields?.note === 'string' ? sourceFields.note : ''
  const sourceHours = hoursText(sourceFields?.open_hours)
  const sourcePrice = typeof sourceFields?.price_vnd === 'number' && Number.isFinite(sourceFields.price_vnd)
    ? sourceFields.price_vnd
    : null
  const sourcePhotos = (Array.isArray(details.images) ? details.images : [])
    .filter((photo): photo is SourcePhoto => Boolean((photo.local_url || photo.url) && photo.source_url && photo.license))
    .filter((photo, i, all) => all.findIndex((other) => other.source_url === photo.source_url) === i)
  const catalogPhotos = Array.isArray(place.image_urls) ? place.image_urls : []

  // Main primary cover photo
  const primaryHeroPhoto =
    sourcePhotos[0]?.local_url ||
    sourcePhotos[0]?.url ||
    catalogPhotos[0] ||
    null

  const venueFacts = details.venue_facts && typeof details.venue_facts === 'object'
    ? details.venue_facts as Record<string, unknown> : {}
  const sourceUrls = details.source_urls && typeof details.source_urls === 'object'
    ? details.source_urls as Record<string, unknown> : {}
  const openingHours = place.opening_hours || hoursText(details.opening_hours) || hoursText(venueFacts.public_hours) || sourceHours || hoursText(details.open_hours)
  const referencePrice = sourcePrice ?? (typeof venueFacts.public_admission_fee_vnd === 'number' ? venueFacts.public_admission_fee_vnd : null)
  const fee = place.ticket_info || textValue(details.fee) || textValue(venueFacts.fee_note)
    || (referencePrice !== null ? t('placeDetail.referencePriceFromSource', { price: formatCurrency(referencePrice) }) : unavailable)
  const website = externalUrl(details.website || place.source_url || textValue(details.source_url)
    || textValue(sourceUrls.venue_official) || textValue(venueFacts.facts_source) || candidateSourceUrl)
  const mapUrl = `https://www.openstreetmap.org/?mlat=${place.latitude}&mlon=${place.longitude}#map=18/${place.latitude}/${place.longitude}`
  const tags = Object.entries(details.osm_tags && typeof details.osm_tags === 'object' ? details.osm_tags : {})
  const experiences = Array.isArray(place.experiences) ? place.experiences : []
  const sourceEvidence = Array.isArray(place.source_evidence) ? place.source_evidence : []

  const metaLabel = (slug: string, fallback: string) => {
    const key = `places.meta.${slug}`
    const val = t(key)
    return val === key ? fallback : val
  }

  const categoryMeta: Record<string, { label: string }> = {
    food: { label: t('placeDetail.catFood') },
    'an-uong': { label: metaLabel('an-uong', isVi ? 'Ẩm thực' : 'Food & Dining') },
    cafe: { label: metaLabel('cafe', isVi ? 'Cà phê' : 'Café') },
    culture: { label: t('placeDetail.catCulture') },
    'tham-quan': { label: metaLabel('tham-quan', isVi ? 'Tham quan & Di sản' : 'Sightseeing') },
    heritage: { label: metaLabel('culture', isVi ? 'Văn hóa & Di sản' : 'Heritage') },
    local_life: { label: metaLabel('tham-quan', isVi ? 'Đời sống bản địa' : 'Local Life') },
    'giai-tri': { label: metaLabel('giai-tri', isVi ? 'Giải trí' : 'Entertainment') },
    handicraft: { label: t('placeDetail.catHandicraft') },
    nature: { label: t('placeDetail.catNature') },
    relaxation: { label: t('placeDetail.catRelaxation') },
    accommodation: { label: t('placeDetail.catAccommodation') },
    'cho-o': { label: metaLabel('cho-o', isVi ? 'Lưu trú' : 'Stay') },
  }

  const cat = categoryMeta[place.category] || {
    label: metaLabel(place.category, place.category),
  }

  const rawDesc = sourceDescription || place.description || unavailable
  const displayDesc = rawDesc.replace(/thuộc nhóm ([a-z-]+)/g, (match, slug: string) =>
    categoryMeta[slug] ? `${t('places.group')} ${categoryMeta[slug].label.toLowerCase()}` : match
  )


  // An admin corrects a community place through its description, so that replaces the visitor summary.
  // Any other place keeps its own description, and the summary follows it.
  const own = place.insight ? ownText(sourceDescription || place.description, place.insight) : ''

  const isCandidate = details.catalog_mode === 'hcmc_catalog_candidate'
  const interiorScene = resolveInteriorSceneForPOI(place)
  const closeInterior = () => {
    setInteriorOpen(false)
    if (searchParams.get('interior')) {
      setSearchParams((prev) => {
        const next = new URLSearchParams(prev)
        next.delete('interior')
        return next
      }, { replace: true })
    }
  }
  const CategoryIcon = categoryIcon(place.category)
  const isCommunity = place.verification_status === 'community'
  const kind = (
    <p className="place-kind">
      <CategoryIcon size={18} aria-hidden="true" /> {[cat.label, isVi ? place.district?.replace(/^District /, 'Quận ') : place.district].filter(Boolean).join(', ')}
    </p>
  )
  const badge = place.verification_status === 'verified'
    ? <p className="status-badge-3d status-verified"><ShieldCheck size={17} aria-hidden="true" /> {t('placeDetail.verified')}</p>
    : isCommunity
      ? <p className="status-badge-3d status-community"><Users size={17} aria-hidden="true" /> {t('insight.badge')}</p>
      : <p className="status-badge-3d status-pending">{t('placeDetail.unverified')}</p>
  const facts: [string, ReactNode][] = [
    [t('placeDetail.address'), <>
      {place.address || t('placeDetail.noAddress')}{' '}
      {place.address && <button type="button" className="link-btn" onClick={copyAddress}>{copied ? t('common.copied') : t('common.copy')}</button>}
    </>],
    [t('placeDetail.openingHours'), openingHours || (isCommunity ? t('placeDetail.hoursUnknown') : unavailable)],
    [t('placeDetail.referencePrice'), fee],
    [t('placeDetail.wheelchair'), details.wheelchair || unavailable],
    ...(details.contact_phone ? [[t('placeDetail.phone'), <a href={`tel:${details.contact_phone}`}>{details.contact_phone}</a>] as [string, ReactNode]] : []),
    ...(website ? [[t('placeDetail.website'), <a href={website} target="_blank" rel="noreferrer">{t('placeDetail.openWebsite')}</a>] as [string, ReactNode]] : []),
    [t('placeDetail.gpsCoords'), <a href={mapUrl} target="_blank" rel="noreferrer">{place.latitude.toFixed(5)}, {place.longitude.toFixed(5)}</a>],
  ]
  const sourceRows: [string, ReactNode][] = [
    ...(isCandidate && sourceFields ? ([
      [t('placeDetail.sourceDesc'), sourceDescription],
      [t('placeDetail.sourceAddress'), sourceAddress],
      [t('placeDetail.sourceHours'), sourceHours],
      [t('placeDetail.sourcePrice'), sourcePrice !== null ? `${formatCurrency(sourcePrice)} (${t('placeDetail.unverified')})` : ''],
      [t('placeDetail.sourceNote'), sourceNote],
    ] as [string, ReactNode][]) : []),
    [t('placeDetail.initialSource'), place.source_url && <a href={place.source_url} target="_blank" rel="noreferrer">{t('placeDetail.openSourceRecord')}</a>],
    [t('placeDetail.license'), details.data_license ? String(details.data_license) : ''],
    [t('placeDetail.dataStatus'), isCommunity ? t('insight.badge') : isCandidate ? t('placeDetail.statusCandidate') : sourceEvidence.length > 0 ? t('placeDetail.statusVerified') : t('placeDetail.statusOsm')],
    [t('placeDetail.recordedAt'), details.updated_at ? formatDateTime(String(details.updated_at)) : ''],
    [t('placeDetail.osmRecord'), details.osm_id ? <a href={mapUrl} target="_blank" rel="noreferrer">osm:{String(details.osm_type || 'node')}/{String(details.osm_id)}</a> : ''],
    [t('placeDetail.evidence'), sourceEvidence.map((ev) => ev.source_type || 'proof').join(', ')],
  ]

  return (
    <article className="page-wrap place-page" data-hue={categoryHue(place.category)}>
      <Link className="place-back" to="/places"><ArrowLeft size={17} aria-hidden="true" /> {t('placeDetail.allPlaces')}</Link>
      <header>
        <div className="place-shot">
          {primaryHeroPhoto && !heroImgFailed
            ? <img src={primaryHeroPhoto} alt={place.name} onError={() => setHeroImgFailed(true)} />
            : <CategoryIcon size={72} strokeWidth={1.25} aria-hidden="true" />}
        </div>
        <h1><span className="plate">{place.name}</span></h1>
      </header>

      <div className="place-cols">
        <div>
          {place.insight ? <>
            {own && !isCommunity && <p className="place-lead">{displayDesc}</p>}
            {kind}
            <PlaceInsight insight={own && isCommunity ? { ...place.insight, summary: own } : place.insight} showPosition={isCommunity}>{badge}</PlaceInsight>
          </> : <>
            <p className="place-lead">{displayDesc}</p>
            {kind}
            {badge}
          </>}
          <div className="place-do">
            {interiorScene && (
              <button
                type="button"
                className="btn-mark inline-flex items-center gap-2"
                onClick={() => setInteriorOpen(true)}
              >
                <Box size={17} aria-hidden="true" />
                {isVi ? 'Xem không gian 3D bên trong' : 'Explore 3D interior'}
              </button>
            )}
            <Link className={interiorScene ? 'btn-line' : 'btn-mark'} to={`/directions?dest=${encodeURIComponent(place.id)}`}>{isVi ? 'Chỉ đường tới đây' : 'Directions here'}</Link>
            {/* The trip solver and the chat leave community places out for now: no dead ends. */}
            {!isCommunity && <>
              <Link className="btn-line" to={`/planner?poi=${encodeURIComponent(id)}`}>{t('placeDetail.planTrip')}</Link>
              <Link className="btn-line" to={`/chat?prompt=${encodeURIComponent(t('placeDetail.askAiPromptDetailed', { name: place.name }))}`}>{t('placeDetail.askAi')}</Link>
            </>}
          </div>

          {interiorScene && (
            <section className="my-5 overflow-hidden rounded-2xl border border-line bg-sheet shadow-sm">
              <div className="grid gap-4 p-4 sm:grid-cols-[200px_1fr] sm:items-center">
                {interiorScene.posterUrl ? (
                  <img
                    src={interiorScene.posterUrl}
                    alt={isVi ? interiorScene.titleVi : interiorScene.titleEn}
                    className="h-36 w-full rounded-xl border border-line object-cover"
                  />
                ) : (
                  <div className="flex h-36 w-full items-center justify-center rounded-xl border border-line bg-paper text-ink">
                    <Box size={40} strokeWidth={1.5} aria-hidden="true" />
                  </div>
                )}
                <div className="space-y-2">
                  <span className="inline-flex items-center gap-1.5 rounded-full border border-line bg-paper px-2.5 py-0.5 text-xs font-semibold text-ink">
                    <Box size={13} aria-hidden="true" />
                    {isVi ? interiorScene.badgeVi : interiorScene.badgeEn}
                  </span>
                  <h2 className="m-0 text-lg font-bold leading-snug text-ink">
                    {isVi ? interiorScene.titleVi : interiorScene.titleEn}
                  </h2>
                  <p className="m-0 text-sm text-muted">
                    {isVi ? interiorScene.subtitleVi : interiorScene.subtitleEn}
                  </p>
                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    <button
                      type="button"
                      className="btn-mark inline-flex items-center gap-1.5"
                      onClick={() => setInteriorOpen(true)}
                    >
                      <Box size={15} aria-hidden="true" />
                      {isVi ? `Bước vào bên trong (${interiorScene.viewpoints.length} góc nhìn)` : `Step inside (${interiorScene.viewpoints.length} views)`}
                    </button>
                  </div>
                </div>
              </div>
            </section>
          )}

          {experiences.length > 0 && (
            <section>
              <h2>{t('placeDetail.experiences', { count: experiences.length })}</h2>
              {experiences.map((exp) => {
                const slots = Array.isArray(exp.slots) ? exp.slots : []
                return (
                  <div className="place-exp" key={exp.id}>
                    <h3><Link to={`/experiences/${encodeURIComponent(exp.id)}`}>{exp.name}</Link></h3>
                    <p>{exp.description || unavailable}</p>
                    <p className="place-exp-facts">
                      <strong>
                        {isCandidate ? t('placeDetail.noExpPrice') : exp.price_vnd > 0 ? formatCurrency(exp.price_vnd) : t('common.free')}
                        {!isCandidate && ` / ${exp.price_basis === 'per_person' ? t('itinerary.perPerson') : t('itinerary.perGroup')}`}
                      </strong>
                      <span>{exp.duration_min > 0 ? t('placeDetail.durationMinutes', { minutes: exp.duration_min }) : t('placeDetail.noDuration')}</span>
                      <span>{exp.indoor ? t('placeDetail.indoor') : t('placeDetail.outdoor')}</span>
                    </p>
                    {slots.length > 0 && (
                      <ul aria-label={t('placeDetail.servingSlots')}>
                        {slots.map((s) => {
                          const count = s.available_remaining ?? s.available_reported
                          return (
                            <li key={s.id}>
                              <strong>{slotTime.formatRange(new Date(s.start_at), new Date(s.end_at))}</strong>
                              <span>{count != null ? t('placeDetail.slotsAvailable', { count }) : t('placeDetail.slotsAvailableOpen')}</span>
                            </li>
                          )
                        })}
                      </ul>
                    )}
                  </div>
                )
              })}
            </section>
          )}

          {sourcePhotos.length > 0 ? (
            <section>
              <h2>{t('placeDetail.sourcePhotos', { count: sourcePhotos.length })}</h2>
              <div className="place-photos">
                {sourcePhotos.map((photo, i) => (
                  <figure key={`${photo.source_url}-${i}`}>
                    <img src={photo.local_url || photo.url} alt={photo.title || place.name} loading="lazy" />
                    <figcaption>
                      <a href={photo.source_url} target="_blank" rel="noreferrer">{photo.attribution || photo.credit_line || photo.title || 'Wikimedia Commons'}</a>,{' '}
                      {photo.license_url ? <a href={photo.license_url} target="_blank" rel="noreferrer">{photo.license}</a> : photo.license}
                    </figcaption>
                  </figure>
                ))}
              </div>
            </section>
          ) : catalogPhotos.length > 1 ? (
            <section>
              <h2>{isVi ? 'Ảnh' : 'Photos'}</h2>
              <div className="place-photos">
                {catalogPhotos.map((url, i) => (
                  <figure key={url}>
                    <img src={url} alt={`${place.name} ${i + 1}`} loading="lazy" />
                    {place.source_attribution && <figcaption>{place.source_attribution}</figcaption>}
                  </figure>
                ))}
              </div>
            </section>
          ) : null}

          <details className="place-source">
            <summary>{t('placeDetail.provenanceAndTransparency')}</summary>
            {isCandidate && sourceFields && <p>{t('placeDetail.provenanceNotice')}</p>}
            <dl>
              {sourceRows.filter(([, value]) => Boolean(value)).map(([term, value]) => <div key={term}><dt>{term}</dt><dd>{value}</dd></div>)}
              {tags.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{String(v)}</dd></div>)}
            </dl>
          </details>
        </div>

        <aside>
          <h2>{t('placeDetail.fieldInfo')}</h2>
          <dl>{facts.map(([term, value]) => <div key={term}><dt>{term}</dt><dd>{value}</dd></div>)}</dl>
          <a href={`https://www.google.com/maps/dir/?api=1&destination=${place.latitude},${place.longitude}`} target="_blank" rel="noreferrer">{t('placeDetail.googleMaps')}</a>
        </aside>
      </div>

      {interiorOpen && interiorScene && (
        <Walkthrough3D
          fullscreen
          url={interiorScene.modelUrl}
          title={isVi ? interiorScene.titleVi : interiorScene.titleEn}
          sceneConfig={interiorScene}
          onClose={closeInterior}
        />
      )}
    </article>
  )
}
