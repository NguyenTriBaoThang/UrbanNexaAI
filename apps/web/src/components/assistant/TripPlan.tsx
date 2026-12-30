import { useEffect, useRef, type ReactNode } from 'react'
import { ArrowLeft, CloudRain, ExternalLink, FileDown, GalleryVerticalEnd, ImageOff, Map as MapIcon, Pin, RefreshCw } from 'lucide-react'
import { useTranslation } from '../../i18n'
import { mealOf, rainable, type Day, type DisruptionReq, type Place } from '../../api/trips'
import { pinned, type Session } from '../trip/assistant'
import DayTransfers from '../trip/DayTransfers'
import { openToday, starsText, stayOf, type Selected } from '../trip/place'
import { photosOf } from '../trip/PlaceCard'
import { freeText, legText, moneyText, multiDayTotal, referenceHeading, roomPrice, stayText, stopPrice, totalText, unchecked } from '../trip/stopFacts'
import { Fit } from './OptionCards'

type Props = {
  session: Session; busy: boolean; guest: boolean; saving: 'idle' | 'saving' | 'failed'; selected: Selected; children?: ReactNode
  onSelect: (selected: Selected) => void
  onSave: () => void
  onBack?: () => void
  onView: (version: number) => void
  onRestore: () => void
  onPin: (placeId: number, on: boolean) => void
  onSwap: (day: number, stop: number) => void
  onDisrupt: (disruption: DisruptionReq) => void
  onRedoDay: (day: number) => void
  /** Another of the known hotels, the next one that fits, or none. */
  onStay: (stay: number | 'other' | 'none') => void
  onPrint: () => void
  onPlanner?: () => void
  onMap: () => void
  /** Opens the itinerary over the whole screen. */
  onWatch: () => void
  feedback: string
  onFeedback: (text: string) => void
  onGroup: () => void
}

export function TripPlan(props: Props) {
  const { session, busy, guest, saving, selected, children, onSelect } = props
  const { locale } = useTranslation()
  const en = locale === 'en'
  const root = useRef<HTMLDivElement>(null)
  const plan = session.plan!
  const { itinerary, places, brief } = plan
  const trip = plan.saved ? session.trip : null
  const old = Boolean(trip && trip.version !== trip.latest)
  const locked = busy || old
  const total = multiDayTotal(itinerary, places)
  const many = itinerary.days.length > 1
  useEffect(() => {
    if (selected) root.current?.querySelector('[data-selected]')?.scrollIntoView({ block: 'nearest' })
  }, [selected])

  return (
    <div ref={root} className="plan">
      {props.onBack && <button type="button" className="link-btn" disabled={busy} onClick={props.onBack}><ArrowLeft size={16} aria-hidden="true" />{en ? 'Compare both itineraries again' : 'So lại hai lịch'}</button>}
      <header className="plan-head">
        <h2 tabIndex={-1}>{many ? (en ? `${itinerary.days.length} days in Saigon` : `${itinerary.days.length} ngày ở Sài Gòn`) : plan.days[0]?.title || itinerary.summary || (en ? 'Your day' : 'Lịch của bạn')}</h2>
        {!many && plan.days[0]?.idea && <p>{plan.days[0].idea}</p>}
        <p className="plan-cost">
          <b>{totalText(total, locale)}</b>
          {many && itinerary.stay_place_id == null && <strong>{en ? 'Accommodation excluded' : 'Chưa gồm tiền phòng'}</strong>}
          {brief?.budget_vnd != null && <span>{en ? 'Limit' : 'Mức tối đa'} {moneyText(brief.budget_vnd, locale)}</span>}
          {unchecked(itinerary, places) && <span>{referenceHeading(locale)}</span>}
        </p>
        <Fit checks={plan.checks} missing={plan.missing} />
        <div className="plan-tools">
          {!plan.saved && brief && <button type="button" className="btn-mark" disabled={saving === 'saving'} onClick={props.onSave}>
            {saving === 'saving' ? (en ? 'Saving' : 'Đang lưu') : guest ? (en ? 'Sign in to save' : 'Đăng nhập để lưu') : (en ? 'Save trip' : 'Lưu chuyến')}
          </button>}
          {trip && trip.versions.length > 1 && <label className="plan-version">{en ? 'Version' : 'Bản'}
            <select value={trip.version} disabled={busy} onChange={(event) => props.onView(Number(event.target.value))}>
              {trip.versions.map((version) => <option key={version} value={version}>{version}{version === trip.latest ? (en ? ' (latest)' : ' (mới nhất)') : ''}</option>)}
            </select>
          </label>}
          <button type="button" className="btn-line" onClick={props.onWatch}><GalleryVerticalEnd size={17} aria-hidden="true" />{en ? 'View plan' : 'Xem lịch'}</button>
          <button type="button" className="btn-line" onClick={props.onPrint}><FileDown size={17} aria-hidden="true" />PDF</button>
          {trip && !old && props.onPlanner && <button type="button" className="btn-line" disabled={busy} onClick={props.onPlanner}>{en ? 'Open in planner' : 'Mở ở bảng lên lịch'}</button>}
        </div>
        {saving === 'failed' && <p className="ask-note is-bad" role="alert">{en ? 'The trip was not saved. It is still in this tab, so you can try again.' : 'Chưa lưu được chuyến. Lịch vẫn còn trong thẻ này, bạn bấm lưu lại nhé.'}</p>}
        {guest && !plan.saved && <p className="plan-hint">{en ? 'This itinerary stays in this browser tab until you sign in.' : 'Lịch này chỉ nằm trong thẻ trình duyệt này cho tới khi bạn đăng nhập.'}</p>}
      </header>

      {old && <div className="ask-note plan-old" role="status">
        <p>{en ? `You are looking at version ${trip!.version}.` : `Bạn đang xem bản ${trip!.version}.`}</p>
        <div className="note-actions">
          <button type="button" className="btn-mark" disabled={busy} onClick={props.onRestore}>{en ? 'Use this version' : 'Dùng lại bản này'}</button>
          <button type="button" className="btn-line" disabled={busy} onClick={() => props.onView(trip!.latest)}>{en ? 'To the latest' : 'Về bản mới nhất'}</button>
        </div>
      </div>}
      {itinerary.conflicts.length > 0 && <ul className="ask-note is-bad plan-conflicts">{itinerary.conflicts.map((conflict, i) => <li key={i}>{conflict.message}</li>)}</ul>}
      {children}
      {many && <Stay {...props} locked={locked} />}

      {itinerary.days.map((day, i) => (
        <section key={i} className="plan-day" aria-label={en ? `Day ${i + 1}` : `Ngày ${i + 1}`}>
          <header>
            <div>
              {many && <h3>{en ? `Day ${i + 1}` : `Ngày ${i + 1}`}{plan.days[i]?.title ? `: ${plan.days[i].title}` : ''}</h3>}
              <p>{dayLine(day, locale)}</p>
            </div>
            {many && brief && <button type="button" className="btn-line btn-sm" disabled={locked} onClick={() => props.onRedoDay(i)}><RefreshCw size={15} aria-hidden="true" />{en ? 'Change this day' : 'Đổi ngày này'}</button>}
            {trip && !old && rainable(day, places, trip.pins) && <button type="button" className="btn-line btn-sm" disabled={busy} onClick={() => props.onDisrupt({ kind: 'rain', day_index: i })}><CloudRain size={15} aria-hidden="true" />{en ? 'If it rains' : 'Nếu trời mưa'}</button>}
          </header>
          <ol className="plan-stops">
            {day.stops.map((stop, j) => {
              const place: Place | undefined = places[stop.place_id]
              const on = selected !== null && selected !== 'stay' && selected.day === i && selected.stop === j
              const held = pinned(session, stop.place_id)
              const meal = mealOf(place?.kind, stop.start_time, locale)
              const hours = place && openToday(place.open_hours, day.date, locale, place.hours_known)
              const leg = day.legs.find((item) => item.from_place_id === stop.place_id && item.to_place_id === day.stops[j + 1]?.place_id)
              const free = leg && freeText(stop, day.stops[j + 1], leg.duration_min, locale)
              return (
                <li key={j} data-selected={on || undefined} data-changed={plan.changed.some(([d, s]) => d === i && s === j) || undefined}>
                  <time>{stop.start_time}</time>
                  <div className="plan-stop">
                    <button type="button" className="plan-name" aria-expanded={on} onClick={() => onSelect(on ? null : { day: i, stop: j })}>{place?.name ?? (en ? 'Unknown place' : 'Địa điểm chưa rõ')}</button>
                    <p className="plan-meta">
                      {meal && <span>{meal}</span>}
                      <span>{stop.duration_min} {en ? 'min' : 'phút'}</span>
                      <span>{stopPrice(stop, place?.kind ?? '', locale)}</span>
                      {place?.area && <span>{place.area}</span>}
                      {held && <span className="plan-held"><Pin size={13} aria-hidden="true" />{en ? 'Kept' : 'Đã ghim'}</span>}
                    </p>
                    {stop.reason && <p>{stop.reason}</p>}
                    {(hours || place?.trust) && <p className="plan-meta">{hours && <span data-warn={place?.hours_known === false || undefined}>{hours}</span>}{place?.trust && <span>{place.trust[locale]}</span>}</p>}
                    {on && <div className="plan-acts">
                      <button type="button" className="chip only-narrow" onClick={props.onMap}><MapIcon size={15} aria-hidden="true" />{en ? 'Map' : 'Bản đồ'}</button>
                      {(trip || brief) && <button type="button" className="chip" aria-pressed={held} disabled={locked} onClick={() => props.onPin(stop.place_id, !held)}>{held ? (en ? 'Unpin' : 'Bỏ ghim') : (en ? 'Keep this stop' : 'Ghim chặng này')}</button>}
                      {(trip || brief) && <button type="button" className="chip" disabled={locked || held} onClick={() => props.onSwap(i, j)}>{en ? 'Swap this place' : 'Đổi chỗ này'}</button>}
                      {trip && <>
                        <button type="button" className="chip" disabled={locked || held} onClick={() => props.onDisrupt({ kind: 'closed', day_index: i, stop_index: j })}>{en ? 'It is closed' : 'Quán đóng cửa'}</button>
                        {[15, 30, 60].map((late) => <button key={late} type="button" className="chip" disabled={locked} onClick={() => props.onDisrupt({ kind: 'late', day_index: i, stop_index: j, minutes: late })}>{en ? `${late} min late` : `Trễ ${late} phút`}</button>)}
                      </>}
                    </div>}
                  </div>
                  {leg && <p className="plan-leg">{legText(leg, locale)}{free && <span>{en ? 'Then' : 'Sau đó'} {free}</span>}</p>}
                </li>
              )
            })}
          </ol>
          {day.legs.some((leg) => leg.from_place_id == null || leg.to_place_id == null || leg.from_place_id === itinerary.stay_place_id) && <details className="plan-transfers"><summary>{en ? 'All transfers of the day' : 'Mọi chặng di chuyển trong ngày'}</summary><DayTransfers day={day} places={places} /></details>}
        </section>
      ))}
      {trip && <GroupFeedback busy={busy} text={props.feedback} onText={props.onFeedback} onSend={props.onGroup} />}
    </div>
  )
}

/** Where the group sleeps. The price is one to go by: nothing is booked, and nobody has asked for a free room. */
function Stay({ session, selected, locked, onSelect, onMap, onStay }: Props & { locked: boolean }) {
  const { locale } = useTranslation()
  const en = locale === 'en'
  const { itinerary, places, brief, stays } = session.plan!
  const stay = stayOf(itinerary, places)
  if (!stay) return brief && <section className="plan-stay is-none" aria-label={en ? 'Place to stay' : 'Chỗ ở'}>
    <p>{en ? 'This itinerary has no place to stay in it.' : 'Lịch này chưa gồm chỗ ở.'}</p>
    <button type="button" className="btn-line btn-sm" disabled={locked} onClick={() => onStay('other')}>{en ? 'Add a hotel' : 'Thêm khách sạn'}</button>
  </section>
  const on = selected === 'stay'
  const [photo] = photosOf(stay)
  const { rooms, total } = stayText(stay, itinerary.days.length, brief?.travelers ?? null, locale)
  const { near, website } = stay.details ?? {}
  const others = stays?.filter(({ id }) => id !== stay.id) ?? []
  return (
    <section className="plan-stay" aria-label={en ? 'Place to stay' : 'Chỗ ở'} data-selected={on || undefined}>
      <h3>{en ? 'Place to stay' : 'Chỗ ở'}<span>{rooms}</span></h3>
      <div className="plan-room">
        <span className="view-thumb"><ImageOff size={20} aria-hidden="true" />{photo && <img key={photo.url} src={photo.url} alt="" referrerPolicy="no-referrer" onError={(event) => { event.currentTarget.hidden = true }} />}</span>
        <div className="plan-stop">
          <button type="button" className="plan-name" aria-expanded={on} onClick={() => onSelect(on ? null : 'stay')}>{stay.name}</button>
          <p className="plan-meta">{[starsText(stay, locale), stay.area].map((text) => text && <span key={text}>{text}</span>)}</p>
          <p><b>{roomPrice(stay, locale)}</b></p>
          {total && <p>{total}</p>}
          {near && near.length > 0 && <p className="plan-near">{en ? 'Near' : 'Gần'} {near.slice(0, 3).join(', ')}</p>}
          {website && /^https?:/i.test(website) && <a className="link-btn" href={website} target="_blank" rel="noreferrer">{en ? 'Hotel website' : 'Trang của khách sạn'}<ExternalLink size={15} aria-hidden="true" /></a>}
        </div>
      </div>
      <div className="plan-acts">
        {on && <button type="button" className="chip only-narrow" onClick={onMap}><MapIcon size={15} aria-hidden="true" />{en ? 'Map' : 'Bản đồ'}</button>}
        {brief && <>
          {others.map((other) => <button key={other.id} type="button" className="chip" disabled={locked} onClick={() => onStay(other.id)}>
            <span>{en ? 'Change to' : 'Đổi sang'} <b>{other.name}</b>, {roomPrice(other, locale, false).replace(/^./, (c) => c.toLowerCase())}</span></button>)}
          {!others.length && <button type="button" className="chip" disabled={locked} onClick={() => onStay('other')}>{en ? 'Another hotel' : 'Đổi khách sạn khác'}</button>}
          <button type="button" className="chip" disabled={locked} onClick={() => onStay('none')}>{en ? 'I have a place to stay' : 'Tôi có chỗ ở rồi'}</button>
        </>}
      </div>
    </section>
  )
}

function dayLine(day: Day, locale: 'vi' | 'en'): string {
  const en = locale === 'en'
  const date = day.date && new Intl.DateTimeFormat(en ? 'en-GB' : 'vi-VN', { weekday: 'long', day: 'numeric', month: 'numeric', timeZone: 'UTC' }).format(new Date(`${day.date}T00:00:00Z`))
  const sky = day.weather_forecast
  const heat = sky?.temperature_2m_min_c != null && sky.temperature_2m_max_c != null && `${Math.round(sky.temperature_2m_min_c)} ${en ? 'to' : 'đến'} ${Math.round(sky.temperature_2m_max_c)}°C`
  const rain = sky?.precipitation_probability_pct ?? day.rain_chance
  return [date && date.replace(/^./, (c) => c.toUpperCase()), heat, rain == null ? (en ? 'no forecast yet' : 'chưa có dự báo thời tiết') : en ? `${rain}% chance of rain` : `khả năng mưa ${rain}%`].filter(Boolean).join(', ')
}

function GroupFeedback({ busy, text, onText, onSend }: { busy: boolean; text: string; onText: (text: string) => void; onSend: () => void }) {
  const { locale } = useTranslation()
  const en = locale === 'en'
  return (
    <details className="plan-group">
      <summary>{en ? 'Add feedback from your group' : 'Dán góp ý của cả nhóm'}</summary>
      <form onSubmit={(event) => { event.preventDefault(); if (text.trim()) onSend() }}>
        <label>{en ? 'What did they say about this version?' : 'Mọi người nói gì về bản này?'}<textarea rows={4} maxLength={2000} required value={text} onChange={(event) => onText(event.target.value)} /></label>
        <p className="plan-hint">{en ? 'You see a preview first. The itinerary changes only when you accept it.' : 'Bạn xem bản nháp trước. Lịch chỉ đổi khi bạn đồng ý.'}</p>
        <button type="submit" className="btn-line" disabled={busy || !text.trim()}>{en ? 'Preview the changes' : 'Xem bản nháp'}</button>
      </form>
    </details>
  )
}
