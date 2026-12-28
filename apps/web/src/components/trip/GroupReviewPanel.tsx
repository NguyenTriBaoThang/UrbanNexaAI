import { type GroupReview } from '../../api/trips'
import { useTranslation } from '../../i18n'
import { multiDayTotal, referenceNote, totalText } from './stopFacts'

export default function GroupReviewPanel({ review, busy, onApply, onCancel }: {
  review: GroupReview; busy: boolean; onApply: () => void; onCancel: () => void
}) {
  const { t, locale } = useTranslation()

  const changedStops = review.changed.map(([dayIndex, stopIndex]) => {
    const stop = review.itinerary.days[dayIndex]?.stops[stopIndex]
    const place = stop ? review.places[stop.place_id] : undefined
    return stop ? `${t('tripChat.dayTitle', { day: dayIndex + 1 })}, ${stop.start_time}: ${place?.name ?? t('tripChat.connectionPoint')}` : null
  }).filter((label): label is string => label != null)

  const unchecked = review.itinerary.days.some((day) => day.stops.some((stop) => stop.est_cost > 0 && !stop.cost_basis))
  return (
    <section aria-label={t('tripChat.groupReviewTitle')} className="ask-card proposal">
      <h3>{t('tripChat.groupReviewTitle')}</h3>
      {review.source_version !== review.base_version && <p className="is-quiet">{t('tripChat.sourceBase', { source: review.source_version, base: review.base_version })}</p>}
      {review.source_is_old && <p className="ask-note">{t('tripChat.outdatedBase')}</p>}
      <p>{review.summary}</p>
      <h4>{t('tripChat.changedStops')}</h4>
      {changedStops.length > 0 ? <ul>{changedStops.map((label) => <li key={label}>{label}</li>)}</ul> : <p className="is-quiet">{t('tripChat.noChangedStops')}</p>}
      {review.unresolved_feedback.length > 0 && <>
        <h4>{t('tripChat.unresolvedDiscussions')}</h4>
        <ul>{review.unresolved_feedback.map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}</ul>
      </>}
      <h4>{t('tripChat.projectedTotalCost')}</h4>
      <p>{totalText(multiDayTotal(review.itinerary, review.places), locale)}{unchecked && ` (${referenceNote(locale)})`}</p>
      {review.itinerary.conflicts.length > 0 && <>
        <h4>{t('tripChat.conflicts')}</h4>
        <ul>{review.itinerary.conflicts.map((conflict, index) => <li key={`${index}-${conflict.message}`}>{conflict.message}</li>)}</ul>
      </>}
      <div className="note-actions">
        <button type="button" disabled={busy} onClick={onApply} className="btn-mark">{locale === 'en' ? 'Use this version' : 'Dùng bản này'}</button>
        <button type="button" disabled={busy} onClick={onCancel} className="btn-line">{t('common.cancel')}</button>
      </div>
    </section>
  )
}
