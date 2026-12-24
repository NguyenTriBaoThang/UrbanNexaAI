import { useEffect, useState } from 'react'
import { contentApi } from '../../api/content'
import { apiErrorMessage } from '../../api/client'
import { useTranslation } from '../../i18n'
import type { ReviewableBooking } from '../../types'
import { StarInput } from './StarRating'
import './content.css'

/** "Rate your experience" card on the traveler profile for attended bookings that have no review yet. */
export function ReviewPrompt() {
  const { locale } = useTranslation()
  const vi = locale === 'vi'
  const [items, setItems] = useState<ReviewableBooking[]>([])
  const [open, setOpen] = useState<string | null>(null)
  const [rating, setRating] = useState(5)
  const [comment, setComment] = useState('')
  const [message, setMessage] = useState('')

  const load = () => contentApi.reviewableBookings().then(setItems).catch(() => setItems([]))
  useEffect(() => { void load() }, [])
  if (items.length === 0 && !message) return null

  const submit = async (bookingId: string) => {
    try {
      await contentApi.reviewBooking(bookingId, rating, comment.trim())
      setMessage(vi ? 'Cảm ơn bạn đã đánh giá!' : 'Thanks for your review!')
      setOpen(null)
      setComment('')
      void load()
    } catch (error) {
      setMessage(apiErrorMessage(error))
    }
  }

  return (
    <section className="set-block">
      <header><h2>{vi ? 'Đánh giá trải nghiệm đã tham gia' : 'Rate experiences you attended'}</h2></header>
      <div className="set-form">
      {message && <p role="status">{message}</p>}
      <div className="review-form">
        {items.map((item) => (
          <div key={item.booking_id}>
            <div className="review-form-row">
              <div>
                <strong>{item.experience_title}</strong>
                <p className="review-date">{new Date(item.slot_start_at).toLocaleString(vi ? 'vi-VN' : 'en-GB', { timeZone: 'Asia/Ho_Chi_Minh', dateStyle: 'medium', timeStyle: 'short' })}</p>
              </div>
              {open !== item.booking_id && (
                <button type="button" className="btn-line" onClick={() => { setOpen(item.booking_id); setRating(5); setComment('') }}>
                  {vi ? 'Đánh giá' : 'Rate'}
                </button>
              )}
            </div>
            {open === item.booking_id && (
              <div>
                <StarInput value={rating} onChange={setRating} label={vi ? 'Số sao' : 'Rating'} />
                <textarea aria-label={vi ? 'Nội dung đánh giá' : 'Review text'} value={comment} maxLength={2000} onChange={(e) => setComment(e.target.value)}
                  placeholder={vi ? 'Chia sẻ cảm nhận của bạn (không bắt buộc)' : 'Share your experience (optional)'} />
                <div className="set-buttons">
                  <button type="button" className="btn-line" onClick={() => setOpen(null)}>{vi ? 'Hủy' : 'Cancel'}</button>
                  <button type="button" className="btn-plate" onClick={() => submit(item.booking_id)}>{vi ? 'Gửi đánh giá' : 'Submit'}</button>
                </div>
              </div>
            )}
          </div>
        ))}
      </div>
      </div>
    </section>
  )
}
