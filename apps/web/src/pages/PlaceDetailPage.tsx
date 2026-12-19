import { useEffect, useState } from 'react'
import {
  ArrowLeft,
  ArrowUpRight,
  Clock3,
  ExternalLink,
  Globe2,
  MapPin,
  Navigation,
  Phone,
  Ticket,
  Users,
  Compass,
  Sparkles,
  Bot,
  Calendar,
  ShieldCheck,
  Copy,
  Check,
  ChevronRight,
  Building,
} from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { getPOI } from '../api/client'
import { useEntityView } from '../analytics'
import { TiltCard3D } from '../components/3d/TiltCard3D'
import { useTranslation } from '../i18n'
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
    return [textValue(hours.days), [textValue(hours.open), textValue(hours.close)].filter(Boolean).join('–')].filter(Boolean).join(' · ')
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

const INTERNAL_TAG_PREFIXES = ['amenity:', 'tourism:', 'historic:', 'leisure:', 'shop:', 'building:', 'osm:', 'source:', 'addr:']
const INTERNAL_TAG_EXACT = new Set(['wikimedia_photo', 'wikidata', 'wikipedia', 'osm_import', 'geojson_import'])

function isTravelerFriendlyTag(tag: string): boolean {
  const lower = tag.trim().toLowerCase()
  if (!lower || INTERNAL_TAG_EXACT.has(lower)) return false
  return !INTERNAL_TAG_PREFIXES.some((prefix) => lower.startsWith(prefix))
}

export function PlaceDetailPage() {
  const { placeId: id = '' } = useParams()
  const navigate = useNavigate()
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
      <div className="page-wrap places-loading-container">
        <div className="places-spinner" />
        <p className="font-medium" style={{ color: 'var(--sg-ink-secondary)' }}>{t('placeDetail.loading')}</p>
      </div>
    )
  }

  if (error || !place) {
    return (
      <div className="page-wrap places-empty-box">
        <p className="text-rose-500 font-semibold mb-4">{error || t('placeDetail.noData')}</p>
        <Link className="btn-primary-3d inline-flex items-center gap-2" to="/places">
          <ArrowLeft size={16} /> {t('placeDetail.backToPlaces')}
        </Link>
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

  const categoryMeta: Record<string, { label: string; icon: string; bg: string }> = {
    food: { label: t('placeDetail.catFood'), icon: '🍜', bg: 'bg-orange-500/20 text-orange-200 border-orange-400/40' },
    'an-uong': { label: metaLabel('an-uong', isVi ? 'Ẩm thực' : 'Food & Dining'), icon: '🍜', bg: 'bg-orange-500/20 text-orange-200 border-orange-400/40' },
    cafe: { label: metaLabel('cafe', isVi ? 'Cà phê' : 'Café'), icon: '☕', bg: 'bg-amber-500/20 text-amber-200 border-amber-400/40' },
    culture: { label: t('placeDetail.catCulture'), icon: '🏛️', bg: 'bg-emerald-500/20 text-emerald-200 border-emerald-400/40' },
    'tham-quan': { label: metaLabel('tham-quan', isVi ? 'Tham quan & Di sản' : 'Sightseeing'), icon: '🏛️', bg: 'bg-emerald-500/20 text-emerald-200 border-emerald-400/40' },
    heritage: { label: metaLabel('culture', isVi ? 'Văn hóa & Di sản' : 'Heritage'), icon: '🏛️', bg: 'bg-emerald-500/20 text-emerald-200 border-emerald-400/40' },
    local_life: { label: metaLabel('tham-quan', isVi ? 'Đời sống bản địa' : 'Local Life'), icon: '🏙️', bg: 'bg-teal-500/20 text-teal-200 border-teal-400/40' },
    'giai-tri': { label: metaLabel('giai-tri', isVi ? 'Giải trí' : 'Entertainment'), icon: '🎭', bg: 'bg-rose-500/20 text-rose-200 border-rose-400/40' },
    handicraft: { label: t('placeDetail.catHandicraft'), icon: '🎨', bg: 'bg-amber-500/20 text-amber-200 border-amber-400/40' },
    nature: { label: t('placeDetail.catNature'), icon: '🌿', bg: 'bg-teal-500/20 text-teal-200 border-teal-400/40' },
    relaxation: { label: t('placeDetail.catRelaxation'), icon: '🍵', bg: 'bg-indigo-500/20 text-indigo-200 border-indigo-400/40' },
    accommodation: { label: t('placeDetail.catAccommodation'), icon: '🏨', bg: 'bg-sky-500/20 text-sky-200 border-sky-400/40' },
    'cho-o': { label: metaLabel('cho-o', isVi ? 'Lưu trú' : 'Stay'), icon: '🏨', bg: 'bg-sky-500/20 text-sky-200 border-sky-400/40' },
  }

  const cat = categoryMeta[place.category] || {
    label: metaLabel(place.category, place.category),
    icon: '📍',
    bg: 'bg-slate-800/70 text-slate-100 border-slate-600/50',
  }

  const rawDesc = sourceDescription || place.description || unavailable
  const displayDesc = rawDesc.replace(/thuộc nhóm ([a-z-]+)/g, (match, slug: string) =>
    categoryMeta[slug] ? `${t('places.group')} ${categoryMeta[slug].label.toLowerCase()}` : match
  )

  const cleanHeroTags = (place.tags ?? []).filter(isTravelerFriendlyTag).slice(0, 6)

  return (
    <article className="page-wrap place-detail-page">
      {/* Top Breadcrumb */}
      <div className="flex items-center justify-between gap-4 mb-5 flex-wrap">
        <Link className="place-back-pill" to="/places">
          <ArrowLeft size={15} /> <span>{t('placeDetail.allPlaces')}</span>
        </Link>
        <div className="place-detail-breadcrumb flex items-center gap-2 text-xs">
          <span>{place.district || (locale === 'en' ? 'Ho Chi Minh City' : 'TP. Hồ Chí Minh')}</span>
          <ChevronRight size={13} />
          <span>{cat.label}</span>
          <ChevronRight size={13} />
          <span className="place-detail-breadcrumb-current font-semibold truncate max-w-[220px]">{place.name}</span>
        </div>
      </div>

      {/* Hero Showcase Banner */}
      <div className="place-hero-banner">
        {primaryHeroPhoto && !heroImgFailed ? (
          <img
            src={primaryHeroPhoto}
            alt={place.name}
            className="place-hero-img"
            onError={() => setHeroImgFailed(true)}
          />
        ) : (
          <div className="place-hero-fallback">
            <span className="text-6xl mb-2">{cat.icon}</span>
            <span className="text-lg font-bold text-slate-100">{cat.label}</span>
          </div>
        )}

        <div className="place-hero-gradient" />

        {/* Floating Content Over Banner */}
        <div className="place-hero-content">
          <div className="flex items-center gap-2 flex-wrap mb-3">
            <span className={`place-hero-badge place-hero-category px-3 py-1 rounded-full text-xs font-bold border backdrop-blur-md ${cat.bg}`}>
              {cat.icon} {cat.label}
            </span>
            <span className="place-hero-badge px-3 py-1 rounded-full text-xs font-semibold bg-slate-900/80 text-slate-100 border border-slate-700 backdrop-blur-md flex items-center gap-1.5">
              <MapPin size={12} className="text-emerald-400" />
              {place.district || (locale === 'en' ? 'District 1, Ho Chi Minh City' : 'Quận 1, TP. Hồ Chí Minh')}
            </span>
            {place.verification_status === 'verified' ? (
              <span className="place-hero-badge place-hero-verified px-3 py-1 rounded-full text-xs font-semibold bg-emerald-500/25 text-emerald-100 border border-emerald-400/40 backdrop-blur-md flex items-center gap-1.5">
                <ShieldCheck size={13} /> {t('placeDetail.verified')}
              </span>
            ) : (
              <span className="place-hero-badge place-hero-unverified px-3 py-1 rounded-full text-xs font-medium bg-amber-500/20 text-amber-100 border border-amber-400/40 backdrop-blur-md">
                {t('placeDetail.unverified')}
              </span>
            )}
          </div>

          <h1 className="place-hero-title">{place.name}</h1>
          <p className="place-hero-desc">{displayDesc}</p>

          {cleanHeroTags.length > 0 && (
            <div className="flex flex-wrap gap-2 mt-3">
              {cleanHeroTags.map((tag) => (
                <span key={tag} className="place-hero-tag">#{tag}</span>
              ))}
            </div>
          )}

          {/* Quick CTA Action Buttons */}
          <div className="place-hero-actions">
            <button
              type="button"
              onClick={() => navigate(`/chat?prompt=${encodeURIComponent(t('placeDetail.askAiPrompt', { name: place.name }))}`)}
              className="btn-primary-3d flex items-center gap-2"
            >
              <Bot size={17} />
              <span>{t('placeDetail.askAi')}</span>
            </button>
            <button
              type="button"
              onClick={() => navigate(`/directions?dest=${encodeURIComponent(place.id)}`)}
              className="btn-secondary-3d flex items-center gap-2"
              style={{ background: 'rgba(250, 247, 240, 0.16)', color: '#FAF7F0', borderColor: 'rgba(250, 247, 240, 0.35)' }}
            >
              <Navigation size={16} />
              <span>{isVi ? 'Chỉ đường tới đây' : 'Directions here'}</span>
            </button>
            <button
              type="button"
              onClick={() => navigate(`/planner?poi=${encodeURIComponent(id)}`)}
              className="btn-secondary-3d flex items-center gap-2"
              style={{ background: 'rgba(250, 247, 240, 0.16)', color: '#FAF7F0', borderColor: 'rgba(250, 247, 240, 0.35)' }}
            >
              <Calendar size={17} />
              <span>{t('placeDetail.planTrip')}</span>
            </button>
          </div>
        </div>
      </div>

      {/* Main Two-Column Content Grid */}
      <div className="place-detail-layout-grid">
        {/* Left Column: Photos, Details, Experiences, Open Data */}
        <div className="place-main-col">
          {/* Photo Gallery Grid if multiple photos */}
          {sourcePhotos.length > 0 ? (
            <section className="place-detail-card" aria-label={t('placeDetail.sourcePhotos', { count: sourcePhotos.length })}>
              <h2 className="section-card-title flex items-center gap-2">
                <Sparkles size={18} style={{ color: 'var(--sg-primary)' }} />
                {t('placeDetail.sourcePhotos', { count: sourcePhotos.length })}
              </h2>
              <div className="place-photo-grid-elevated">
                {sourcePhotos.map((photo, i) => (
                  <figure key={`${photo.source_url}-${i}`} className="place-photo-figure">
                    <img
                      src={photo.local_url || photo.url}
                      alt={photo.title || place.name}
                      loading="lazy"
                    />
                    <figcaption>
                      <a href={photo.source_url} target="_blank" rel="noreferrer" className="credit-link">
                        {photo.attribution || photo.credit_line || photo.title || 'Wikimedia Commons'}
                      </a>
                      <span className="license-tag">
                        {photo.license_url ? (
                          <a href={photo.license_url} target="_blank" rel="noreferrer">
                            {photo.license}
                          </a>
                        ) : (
                          photo.license
                        )}
                      </span>
                    </figcaption>
                  </figure>
                ))}
              </div>
            </section>
          ) : catalogPhotos.length > 1 ? (
            <section className="place-detail-card">
              <h2 className="section-card-title flex items-center gap-2">
                <Sparkles size={18} style={{ color: 'var(--sg-primary)' }} />
                {t('placeDetail.noPhotoTitle')}
              </h2>
              <div className="place-photo-grid-elevated">
                {catalogPhotos.map((url, i) => (
                  <figure key={i} className="place-photo-figure">
                    <img src={url} alt={`${place.name} ${i + 1}`} loading="lazy" />
                    <figcaption>
                      <span className="text-slate-400 text-xs">
                        {place.source_attribution || (locale === 'en' ? 'Ho Chi Minh City Archive Photography' : 'Ảnh tư liệu catalog TP. Hồ Chí Minh')}
                      </span>
                    </figcaption>
                  </figure>
                ))}
              </div>
            </section>
          ) : details.catalog_mode === 'hcmc_catalog_candidate' ? (
            <section className="place-detail-card">
              <h2 className="section-card-title flex items-center gap-2">
                <Sparkles size={18} style={{ color: 'var(--sg-primary)' }} />
                {t('placeDetail.noPhotoTitle')}
              </h2>
              <p className="text-sm text-slate-400">
                {t('placeDetail.noPhotoDesc')}
              </p>
            </section>
          ) : null}

          {details.catalog_mode === 'hcmc_catalog_candidate' && sourceFields && (
            <section className="place-detail-card">
              <h2 className="section-card-title flex items-center gap-2">
                <MapPin size={18} style={{ color: 'var(--sg-accent)' }} />
                {t('placeDetail.provenanceTitle')}
              </h2>
              <p className="text-xs mb-4" style={{ color: 'var(--sg-accent)' }}>
                {t('placeDetail.provenanceNotice')}
              </p>
              <div className="place-provenance-box">
                {sourceDescription && <div className="provenance-item"><span className="provenance-label">{t('placeDetail.sourceDesc')}</span><span className="provenance-val">{sourceDescription}</span></div>}
                {sourceAddress && <div className="provenance-item"><span className="provenance-label">{t('placeDetail.sourceAddress')}</span><span className="provenance-val">{sourceAddress}</span></div>}
                {sourceHours && <div className="provenance-item"><span className="provenance-label">{t('placeDetail.sourceHours')}</span><span className="provenance-val">{sourceHours}</span></div>}
                {sourcePrice !== null && <div className="provenance-item"><span className="provenance-label">{t('placeDetail.sourcePrice')}</span><span className="provenance-val">{formatCurrency(sourcePrice)} · {t('placeDetail.unverified')}</span></div>}
                {sourceNote && <div className="provenance-item"><span className="provenance-label">{t('placeDetail.sourceNote')}</span><span className="provenance-val">{sourceNote}</span></div>}
              </div>
            </section>
          )}

          {/* Experiences inside this POI */}
          {experiences.length > 0 && (
            <section className="place-detail-card">
              <h2 className="section-card-title flex items-center gap-2">
                <Calendar size={18} style={{ color: 'var(--sg-primary)' }} />
                {t('placeDetail.experiences', { count: experiences.length })}
              </h2>
              <div className="place-exp-list">
                {experiences.map((exp) => {
                  const slots = Array.isArray(exp.slots) ? exp.slots : []
                  return (
                    <div className="place-exp-item-card" key={exp.id}>
                      <div className="flex items-start justify-between gap-4 flex-wrap">
                        <div>
                          <h3 className="place-exp-title"><Link to={`/experiences/${encodeURIComponent(exp.id)}`}>{exp.name} <ArrowUpRight size={14} className="inline" /></Link></h3>
                          <p className="place-exp-desc">{exp.description || unavailable}</p>
                        </div>
                        <div className="place-exp-price-badge">
                          {details.catalog_mode === 'hcmc_catalog_candidate' ? t('placeDetail.noExpPrice') : exp.price_vnd > 0 ? formatCurrency(exp.price_vnd) : t('common.free')}
                          {details.catalog_mode !== 'hcmc_catalog_candidate' && <span className="text-[10px] text-slate-400 font-normal"> / {exp.price_basis === 'per_person' ? t('itinerary.perPerson') : t('itinerary.perGroup')}</span>}
                        </div>
                      </div>

                      <div className="flex items-center gap-3 text-xs text-slate-300 mt-2">
                        <span className="flex items-center gap-1.5">
                          <Clock3 size={13} style={{ color: 'var(--sg-gold)' }} />
                          {exp.duration_min > 0 ? t('placeDetail.durationMinutes', { minutes: exp.duration_min }) : t('placeDetail.noDuration')}
                        </span>
                        <span className="flex items-center gap-1.5">
                          <Compass size={13} style={{ color: 'var(--sg-primary)' }} />
                          {exp.indoor ? t('placeDetail.indoor') : t('placeDetail.outdoor')}
                        </span>
                      </div>

                      {slots.length > 0 && (
                        <div className="place-slots-box mt-3">
                          <span className="text-xs font-semibold text-slate-400 block mb-2">
                            {t('placeDetail.servingSlots')}
                          </span>
                          <div className="flex flex-wrap gap-2">
                            {slots.map((s) => {
                              const count = s.available_remaining ?? s.available_reported
                              return (
                                <div key={s.id} className="place-slot-pill">
                                  <span className="place-slot-time">
                                    {slotTime.formatRange(new Date(s.start_at), new Date(s.end_at))}
                                  </span>
                                  <span className="place-slot-cap">
                                    {count != null ? t('placeDetail.slotsAvailable', { count }) : t('placeDetail.slotsAvailableOpen')}
                                  </span>
                                </div>
                              )
                            })}
                          </div>
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            </section>
          )}

          {/* Data Provenance & Transparency (Open Data) */}
          <section className="place-detail-card place-transparency-card">
            <h2 className="section-card-title flex items-center gap-2">
              <Building size={18} style={{ color: 'var(--sg-primary)' }} />
              {t('placeDetail.provenanceAndTransparency')}
            </h2>
            <div className="place-provenance-box">
              {place.source_url && (
                <div className="provenance-item">
                  <span className="provenance-label">{t('placeDetail.initialSource')}</span>
                  <span className="provenance-val">
                    <a href={place.source_url} target="_blank" rel="noreferrer" className="provenance-link flex items-center gap-1">
                      {t('placeDetail.openSourceRecord')} <ExternalLink size={12} />
                    </a>
                  </span>
                </div>
              )}

              {Boolean(details.data_license) && (
                <div className="provenance-item">
                  <span className="provenance-label">{t('placeDetail.license')}</span>
                  <span className="provenance-val font-mono">{String(details.data_license)}</span>
                </div>
              )}

              <div className="provenance-item">
                <span className="provenance-label">{t('placeDetail.dataStatus')}</span>
                <span className="provenance-val">
                  {details.catalog_mode === 'hcmc_catalog_candidate'
                    ? t('placeDetail.statusCandidate')
                    : sourceEvidence.length > 0
                    ? t('placeDetail.statusVerified')
                    : t('placeDetail.statusOsm')}
                </span>
              </div>

              {Boolean(details.updated_at) && (
                <div className="provenance-item">
                  <span className="provenance-label">{t('placeDetail.recordedAt')}</span>
                  <span className="provenance-val">{formatDateTime(String(details.updated_at))}</span>
                </div>
              )}

              {Boolean(details.osm_id) && (
                <div className="provenance-item">
                  <span className="provenance-label">{t('placeDetail.osmRecord')}</span>
                  <span className="provenance-val">
                    <a href={mapUrl} target="_blank" rel="noreferrer" className="provenance-link flex items-center gap-1 font-mono">
                      osm:{String(details.osm_type || 'node')}/{String(details.osm_id)} ({t('placeDetail.viewOsm')} <ExternalLink size={12} />)
                    </a>
                  </span>
                </div>
              )}

              {sourceEvidence.length > 0 && (
                <div className="provenance-item">
                  <span className="provenance-label">{t('placeDetail.evidence')}</span>
                  <span className="provenance-val flex flex-wrap gap-1.5">
                    {sourceEvidence.map((ev, i) => (
                      <span key={i} className="source-evidence-badge">
                        {ev.source_type || 'proof'}
                      </span>
                    ))}
                  </span>
                </div>
              )}
            </div>

            {tags.length > 0 && (
              <details className="place-osm-tags-details mt-4">
                <summary className="cursor-pointer text-xs font-semibold text-slate-400 transition-colors">
                  <span>{t('placeDetail.osmTags', { count: tags.length })}</span>
                </summary>
                <div className="place-osm-tags-grid mt-2">
                  {tags.map(([k, v]) => (
                    <div key={k} className="osm-tag-item">
                      <span className="osm-tag-key font-mono">{k}</span>
                      <span className="osm-tag-val">{String(v)}</span>
                    </div>
                  ))}
                </div>
              </details>
            )}
          </section>
        </div>

        {/* Right Column: 3D Traveler Field Pass / Boarding Ticket */}
        <aside className="place-sidebar-col">
          <TiltCard3D maxTilt={4} scale={1.006} elevation="postcard">
            <div className="place-sidebar-card place-ticket-sidebar">
              <div className="place-ticket-header">
                <h3 className="text-sm font-bold flex items-center gap-2" style={{ color: 'var(--sg-ink)', margin: 0 }}>
                  <MapPin size={16} style={{ color: 'var(--sg-primary)' }} />
                  {t('placeDetail.fieldInfo')}
                </h3>
                <span className="place-ticket-code">SGN · PASS</span>
              </div>

              <div className="space-y-4">
                {/* Address */}
                <div className="side-info-item">
                  <div className="flex items-center justify-between gap-2 text-xs text-slate-400 mb-1">
                    <span className="flex items-center gap-1.5 font-medium">
                      <MapPin size={13} className="shrink-0" style={{ color: 'var(--sg-primary)' }} />
                      <span>{t('placeDetail.address')}</span>
                    </span>
                    {place.address && (
                      <button
                        type="button"
                        onClick={copyAddress}
                        className="text-[11px] font-semibold flex items-center gap-1 transition-colors"
                        style={{ color: 'var(--sg-primary)' }}
                        title={t('placeDetail.copyAddress')}
                      >
                        {copied ? <Check size={11} /> : <Copy size={11} />}
                        <span>{copied ? t('common.copied') : t('common.copy')}</span>
                      </button>
                    )}
                  </div>
                  <p className="text-xs text-slate-200 font-medium leading-relaxed">
                    {place.address || t('placeDetail.noAddress')}
                  </p>
                </div>

                {/* Coordinates */}
                <div className="side-info-item">
                  <div className="flex items-center gap-2 text-xs text-slate-400 mb-1">
                    <Compass size={13} className="shrink-0" style={{ color: 'var(--sg-primary)' }} />
                    <span>{t('placeDetail.gpsCoords')}</span>
                  </div>
                  <a
                    href={mapUrl}
                    target="_blank"
                    rel="noreferrer"
                    className="text-xs font-semibold hover:underline flex items-center gap-1 font-mono"
                    style={{ color: 'var(--sg-primary)' }}
                  >
                    {place.latitude.toFixed(6)}, {place.longitude.toFixed(6)}
                    <ExternalLink size={12} />
                  </a>
                </div>

                {/* Opening Hours */}
                <div className="side-info-item">
                  <div className="flex items-center gap-2 text-xs text-slate-400 mb-1">
                    <Clock3 size={13} className="shrink-0" style={{ color: 'var(--sg-gold)' }} />
                    <span>{t('placeDetail.openingHours')}</span>
                  </div>
                  <p className="text-xs text-slate-200 font-medium">
                    {openingHours || unavailable}
                  </p>
                </div>

                {/* Fee */}
                <div className="side-info-item">
                  <div className="flex items-center gap-2 text-xs text-slate-400 mb-1">
                    <Ticket size={13} className="shrink-0" style={{ color: 'var(--sg-accent)' }} />
                    <span>{t('placeDetail.referencePrice')}</span>
                  </div>
                  <p className="text-xs text-slate-200 font-medium">
                    {fee}
                  </p>
                </div>

                {/* Wheelchair */}
                <div className="side-info-item">
                  <div className="flex items-center gap-2 text-xs text-slate-400 mb-1">
                    <Users size={13} className="shrink-0" style={{ color: 'var(--sg-primary)' }} />
                    <span>{t('placeDetail.wheelchair')}</span>
                  </div>
                  <p className="text-xs text-slate-200 font-medium">
                    {details.wheelchair || unavailable}
                  </p>
                </div>

                {/* Phone & Contact */}
                {details.contact_phone && (
                  <div className="side-info-item">
                    <div className="flex items-center gap-2 text-xs text-slate-400 mb-1">
                      <Phone size={13} className="shrink-0" style={{ color: 'var(--sg-primary)' }} />
                      <span>{t('placeDetail.phone')}</span>
                    </div>
                    <a href={`tel:${details.contact_phone}`} className="text-xs hover:underline font-semibold" style={{ color: 'var(--sg-primary)' }}>
                      {details.contact_phone}
                    </a>
                  </div>
                )}

                {/* Website */}
                {website && (
                  <div className="side-info-item">
                    <div className="flex items-center gap-2 text-xs text-slate-400 mb-1">
                      <Globe2 size={13} className="shrink-0" style={{ color: 'var(--sg-primary)' }} />
                      <span>{t('placeDetail.website')}</span>
                    </div>
                    <a href={website} target="_blank" rel="noreferrer" className="text-xs hover:underline flex items-center gap-1 font-semibold break-all" style={{ color: 'var(--sg-primary)' }}>
                      {t('placeDetail.openWebsite')} <ExternalLink size={12} />
                    </a>
                  </div>
                )}
              </div>

              {/* Quick Action Buttons on Side Panel */}
              <div className="mt-5 pt-4 border-t border-slate-800 space-y-2.5">
                <button
                  type="button"
                  onClick={() => navigate(`/directions?dest=${encodeURIComponent(place.id)}`)}
                  className="place-action-btn-route"
                >
                  <Navigation size={15} />
                  <span>{isVi ? 'Chỉ đường & Ghé ngang (M2)' : 'Smart Route & Detours'}</span>
                </button>

                <button
                  type="button"
                  onClick={() => navigate(`/chat?prompt=${encodeURIComponent(t('placeDetail.askAiPromptDetailed', { name: place.name }))}`)}
                  className="place-action-btn-secondary"
                >
                  <Bot size={15} />
                  <span>{t('placeDetail.askAiButton')}</span>
                </button>

                <a
                  href={`https://www.google.com/maps/dir/?api=1&destination=${place.latitude},${place.longitude}`}
                  target="_blank"
                  rel="noreferrer"
                  className="place-action-btn-secondary"
                >
                  <MapPin size={14} />
                  <span>{t('placeDetail.googleMaps')}</span>
                </a>
              </div>
            </div>
          </TiltCard3D>
        </aside>
      </div>
    </article>
  )
}
