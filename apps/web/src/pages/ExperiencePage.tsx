import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft } from 'lucide-react'
import { useEntityView } from '../analytics'
import { contentApi } from '../api/content'
import '../components/content/content.css'
import { ReviewsPanel } from '../components/content/ReviewsPanel'
import { Stars } from '../components/content/StarRating'
import { VerificationBadge } from '../components/common/StatusBadge'
import { useTranslation } from '../i18n'
import { tagLabel } from '../tags'
import type { Experience } from '../types'

export function ExperiencePage() {
  const { experienceId = '' } = useParams()
  const { locale, formatCurrency } = useTranslation()
  const vi = locale === 'vi'
  const [experience, setExperience] = useState<Experience | null>(null)
  const [missing, setMissing] = useState(false)

  useEffect(() => {
    setExperience(null)
    setMissing(false)
    contentApi.experience(experienceId).then(setExperience).catch(() => setMissing(true))
  }, [experienceId])
  useEntityView(experience ? { entity_type: 'experience', entity_id: experience.id } : null)

  const when = (value: string) => new Intl.DateTimeFormat(vi ? 'vi-VN' : 'en-GB', { weekday: 'long', day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'Asia/Ho_Chi_Minh' }).format(new Date(value))
  const openSlots = (experience?.slots ?? []).filter((slot) => !['full', 'unavailable', 'cancelled'].includes(slot.status))

  return (
    <div className={`page-wrap ${missing ? '' : 'place-page'}`}>
      <Link to="/explore" className="place-back"><ArrowLeft size={16} /> {vi ? 'Khám phá' : 'Explore'}</Link>
      {missing && (
        <section className="places-empty-box">
          <h1>{vi ? 'Không tìm thấy trải nghiệm này' : 'This experience was not found'}</h1>
          <p>{vi ? 'Trải nghiệm không tồn tại hoặc hiện không mở cho khách.' : 'It does not exist or is not open to visitors.'}</p>
          <Link to="/explore" className="btn-plate">{vi ? 'Xem trải nghiệm khác' : 'See other experiences'}</Link>
        </section>
      )}
      {!experience && !missing && <div className="place-shot skeleton" role="status" aria-label={vi ? 'Đang tải' : 'Loading'} />}
      {experience && (
        <>
          <div className="place-shot">
            {experience.poi.image_urls?.[0] && <img src={experience.poi.image_urls[0]} alt={experience.poi.name} />}
          </div>
          <h1><span className="plate">{experience.name}</span></h1>
          <div className="place-cols">
            <div>
              {(experience.rating_count ?? 0) > 0 && experience.rating_average != null && (
                <p className="exp-rating"><Stars value={experience.rating_average} /> {experience.rating_average.toFixed(1)} ({vi ? `${experience.rating_count} đánh giá` : `${experience.rating_count} reviews`})</p>
              )}
              {experience.description && <p className="place-lead">{experience.description}</p>}
              <VerificationBadge status={experience.data_mode === 'real' ? 'verified' : 'simulated'} />
              <div className="place-do">
                <Link to={`/planner?poi=${encodeURIComponent(experience.poi_id)}`} className="btn-mark">{vi ? 'Thêm vào lịch trình' : 'Add to an itinerary'}</Link>
                <Link to={`/chat?prompt=${encodeURIComponent(vi ? `Xếp lịch trình có "${experience.name}"` : `Plan a day that includes "${experience.name}"`)}`} className="btn-line">{vi ? 'Nhờ AI xếp lịch' : 'Ask the AI to plan'}</Link>
              </div>

              <section>
                <h2>{vi ? 'Khung giờ sắp tới' : 'Upcoming time slots'}</h2>
                {openSlots.length === 0 ? (
                  <p>{vi ? 'Hiện chưa có khung giờ mở. Hãy quay lại sau.' : 'No open time slots right now. Please check back later.'}</p>
                ) : (
                  <ul className="exp-slots">
                    {openSlots.map((slot) => {
                      const remaining = slot.available_remaining ?? slot.available_reported
                      return (
                        <li key={slot.id}>
                          <strong>{when(slot.start_at)}</strong>
                          <span>{remaining == null ? (vi ? 'Chưa rõ số chỗ' : 'Availability unconfirmed') : vi ? `Còn ${remaining} chỗ` : `${remaining} left`}</span>
                        </li>
                      )
                    })}
                  </ul>
                )}
                <p className="exp-note">{vi ? 'Bạn đặt chỗ trong lịch trình, sau khi đã có khung giờ phù hợp.' : 'You book inside your itinerary, once a suitable time slot is picked.'}</p>
              </section>
              <section><ReviewsPanel experienceId={experience.id} /></section>
            </div>
            <aside>
              <dl>
                <div><dt>{vi ? 'Giá mỗi người' : 'Price per person'}</dt><dd className="exp-price">{experience.price_vnd === 0 ? (vi ? 'Miễn phí' : 'Free') : formatCurrency(experience.price_vnd)}</dd></div>
                <div><dt>{vi ? 'Thời lượng' : 'Duration'}</dt><dd>{experience.duration_min} {vi ? 'phút' : 'minutes'}</dd></div>
                <div><dt>{vi ? 'Không gian' : 'Setting'}</dt><dd>{experience.indoor ? (vi ? 'Trong nhà' : 'Indoor') : (vi ? 'Ngoài trời' : 'Outdoor')}</dd></div>
                {experience.provider_name && <div><dt>{vi ? 'Đơn vị tổ chức' : 'Host'}</dt><dd>{experience.provider_name}</dd></div>}
                <div><dt>{vi ? 'Địa điểm' : 'Place'}</dt><dd><Link to={`/places/${experience.poi_id}`}>{experience.poi.name}</Link></dd></div>
                {experience.intent_tags.length > 0 && <div><dt>{vi ? 'Phù hợp với' : 'Good for'}</dt><dd>{experience.intent_tags.map((tag) => tagLabel(tag, locale)).join(', ')}</dd></div>}
              </dl>
            </aside>
          </div>
        </>
      )}
    </div>
  )
}
