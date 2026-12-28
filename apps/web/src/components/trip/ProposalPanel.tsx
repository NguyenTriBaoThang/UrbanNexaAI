import { useEffect, useRef } from 'react'
import { noFeasibleText, signed, type Itinerary, type Proposal } from '../../api/trips'
import { useTranslation } from '../../i18n'
import { deltaKnown, moneyText, referenceHeading, referencePrice } from './stopFacts'

export default function ProposalPanel({ proposal, itinerary, busy, onApply, onClose }: {
  proposal: Proposal; itinerary: Itinerary; busy: boolean; onApply: (option: number) => void; onClose: () => void
}) {
  const { locale } = useTranslation()
  const en = locale === 'en'
  const ref = useRef<HTMLElement>(null)
  // The panel opens above the stops, while the button that asked for it is often far below.
  useEffect(() => { ref.current?.scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }) }, [proposal])
  return (
    <section ref={ref} aria-live="polite" className="ask-card proposal">
      <div className="proposal-head">
        <h3>{en ? 'Alternatives' : 'Phương án thay thế'}</h3>
        <button type="button" onClick={onClose} className="link-btn">{en ? 'Close' : 'Đóng'}</button>
      </div>
      {!!proposal.options?.length && proposal.options.some((o) => o.itinerary.days.some((day) => day.stops.some((stop) => stop.est_cost > 0 && !stop.cost_basis))) && <p className="is-quiet">{referenceHeading(locale)}</p>}
      {proposal.no_feasible && (
        <ul>
          {noFeasibleText(proposal.no_feasible, locale).map((t) => <li key={t}>{t}</li>)}
        </ul>
      )}
      <ol>
        {proposal.options?.map((o, i) => {
          const m = o.metrics
          return (
            <li key={i}>
              <h4>{en ? `Option ${i + 1}` : o.title}</h4>
              <p className="is-quiet">{en ? (o.added.length ? `New: ${o.added.map((id) => o.places[id]?.name).filter(Boolean).join(', ')}` : 'Same places, new times') : o.explanation}</p>
              <dl>
                <div><dt>{en ? 'Cost' : 'Chi phí'}</dt><dd>{deltaKnown(itinerary, o.itinerary) ? signed(m.cost_delta, (x) => moneyText(x, locale), locale) : referencePrice(0, '', locale)}</dd></div>
                <div><dt>{en ? 'Travel' : 'Di chuyển'}</dt><dd>{signed(m.travel_min_delta, (x) => `${x} ${en ? 'min' : 'phút'}`, locale)}</dd></div>
                <div><dt>{en ? 'Day ends' : 'Xong lúc'}</dt><dd>{m.day_end_after}</dd></div>
              </dl>
              <button type="button" disabled={busy} onClick={() => onApply(i)} className="btn-mark">
                {en ? 'Use this' : 'Dùng phương án này'}
              </button>
            </li>
          )
        })}
      </ol>
    </section>
  )
}
