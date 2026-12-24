import { Link } from 'react-router-dom'
import { Clock3, MapPin, Star, Wallet } from 'lucide-react'
import { useJourney } from '../../journey'
import { SourceDetails } from '../journey/SourceDetails'
import type { Experience } from '../../types'
import { VerificationBadge } from '../common/StatusBadge'
import { useTranslation } from '../../i18n'
import { tagLabel } from '../../tags'
import { areaLabel, categoryHue, categoryIcon } from '../../categories'

export function ExperienceCard({
  experience,
  selected,
  onSelect,
}: {
  experience: Experience
  selected?: boolean
  onSelect: () => void
}) {
  const { t, locale } = useTranslation()
  const { trip, toggleExperience } = useJourney()
  const vi = locale === 'vi'
  const lang = vi ? 'vi-VN' : 'en-US'
  const included = trip.selected.some((item) => item.id === experience.id)
  const isSimulated = experience.data_mode === 'simulated'
  const sourceCandidate = experience.poi.details?.source_candidate
  const sourceFields = sourceCandidate && typeof sourceCandidate === 'object'
    ? (sourceCandidate as Record<string, unknown>).source_fields
    : undefined
  const sourceDescription = sourceFields && typeof sourceFields === 'object'
    ? (sourceFields as Record<string, unknown>).description
    : undefined
  const description = isSimulated && typeof sourceDescription === 'string' && sourceDescription.trim()
    ? sourceDescription
    : experience.description

  const Icon = categoryIcon(experience.poi.category)
  const sourcePhoto = experience.poi.details?.images?.find((item) => (item.local_url || item.url) && item.source_url && item.license)
  const photoUrl = (sourcePhoto && (sourcePhoto.local_url || sourcePhoto.url)) || experience.poi.image_urls?.[0] || null
  const slot = isSimulated ? undefined : experience.slots.find((item) => !['full', 'unavailable', 'cancelled'].includes(item.status))
  const time = slot
    ? new Intl.DateTimeFormat(lang, { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Ho_Chi_Minh' }).format(new Date(slot.start_at))
    : ''
  const evidence = experience.data_mode === 'real' ? experience.source_evidence?.[0] : undefined
  const price = isSimulated
    ? (vi ? 'Giá chưa xác minh' : 'Price unverified')
    : experience.price_vnd > 0
      ? `${experience.price_vnd.toLocaleString(lang)}${experience.price_basis === 'per_person' ? (vi ? '₫ / người' : ' VND / person') : (vi ? '₫ / nhóm' : ' VND / group')}`
      : (vi ? 'Miễn phí' : 'Free')

  return (
    <article className={`exp-card ${selected ? 'is-selected' : ''}`} data-hue={categoryHue(experience.poi.category)} onClick={onSelect}>
      <div className="exp-photo">
        <Icon size={32} strokeWidth={1.5} aria-hidden="true" />
        {photoUrl && <img src={photoUrl} alt="" loading="lazy" onError={(event) => { event.currentTarget.hidden = true }} />}
      </div>
      <div className="exp-body">
        <h3><button type="button" aria-pressed={!!selected}>{experience.name}</button></h3>
        <p className="exp-where">
          <span>{areaLabel(experience.poi.district) || (vi ? 'TP. Hồ Chí Minh' : 'Ho Chi Minh City')}</span>
          {experience.rating_average != null && (experience.rating_count ?? 0) > 0 && (
            <span title={vi ? `${experience.rating_count} đánh giá` : `${experience.rating_count} reviews`}>
              <Star size={14} fill="currentColor" aria-hidden="true" /> {experience.rating_average.toFixed(1)} ({experience.rating_count})
            </span>
          )}
          <VerificationBadge status={experience.data_mode === 'real' ? 'verified' : 'simulated'} />
        </p>
        <p className="exp-desc">{description}</p>
        <ul className="exp-facts">
          <li><Wallet size={16} aria-hidden="true" /> {price}</li>
          <li>
            <Clock3 size={16} aria-hidden="true" />{' '}
            {isSimulated ? (vi ? 'Thời lượng chưa xác minh' : 'Duration unverified') : `${experience.duration_min} ${t('explore.minutes')}, ${experience.indoor ? (vi ? 'trong nhà' : 'indoor') : (vi ? 'ngoài trời' : 'outdoor')}`}
          </li>
          <li>
            <MapPin size={16} aria-hidden="true" />{' '}
            {isSimulated ? (vi ? 'Lịch mô phỏng, không đặt chỗ' : 'Simulated schedule, not bookable') : slot ? t('explore.slotNotice', { time }) : t('explore.noFixedSlot')}
          </li>
        </ul>
        {experience.intent_tags.length > 0 && <p className="exp-tags">{experience.intent_tags.slice(0, 3).map((tag) => tagLabel(tag, locale)).join(', ')}</p>}
        <div className="exp-actions" onClick={(event) => event.stopPropagation()}>
          {experience.slots.length > 0 && (trip.demo || experience.data_mode === 'real') && (
            <button
              type="button"
              className={included ? 'btn-line btn-sm' : 'btn-plate btn-sm'}
              disabled={!included && trip.selected.length >= 6}
              onClick={() => toggleExperience({ id: experience.id, name: experience.name, poiId: experience.poi_id })}
            >
              {included ? (vi ? 'Bỏ khỏi hành trình' : 'Remove from trip') : (vi ? 'Chọn vào hành trình' : 'Add to trip')}
            </button>
          )}
          <Link to={`/experiences/${experience.id}`}>{vi ? 'Chi tiết trải nghiệm' : 'Experience details'}</Link>
          <Link to={`/places/${encodeURIComponent(experience.poi.id)}`}>{vi ? 'Xem địa điểm' : 'View place'}</Link>
        </div>
        <div className="exp-source" onClick={(event) => event.stopPropagation()}>
          {experience.data_mode === 'real' && <SourceDetails sources={[...(experience.poi.source_evidence || []), ...(experience.source_evidence || [])]} />}
          {experience.data_mode === 'real' && slot?.confirmed_at && slot.expires_at && (
            <span>
              {vi ? 'Cơ sở xác nhận lúc' : 'Confirmed by the venue at'} {new Date(slot.confirmed_at).toLocaleString(lang)}, {vi ? 'hiệu lực đến' : 'valid until'} {new Date(slot.expires_at).toLocaleString(lang)}
            </span>
          )}
          {evidence && (
            <a href={evidence.source_uri} target="_blank" rel="noreferrer">
              {evidence.source_label || (vi ? 'Xem nguồn đã duyệt' : 'View the approved source')}
              {evidence.expires_at && ` (${vi ? 'đến' : 'until'} ${new Date(evidence.expires_at).toLocaleDateString(lang)})`}
            </a>
          )}
          {photoUrl && (sourcePhoto ? (
            <a href={sourcePhoto.source_url} target="_blank" rel="noreferrer">
              {vi ? 'Ảnh' : 'Photo'}: {sourcePhoto.attribution || sourcePhoto.credit_line || sourcePhoto.title}, {sourcePhoto.license}
            </a>
          ) : experience.poi.source_attribution && <span>{experience.poi.source_attribution}</span>)}
        </div>
      </div>
    </article>
  )
}
