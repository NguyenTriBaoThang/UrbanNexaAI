import { landmarkHue } from '../categories'
import { lazy, Suspense, useEffect, useRef, useState, type CSSProperties } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { BedDouble, Box, Landmark, Leaf, Trees, Utensils } from 'lucide-react'
import { getPOIs } from '../api/client'
import { SiteNotice } from '../components/common/SiteNotice'
import { EmailVerificationBanner } from '../components/account/EmailVerificationBanner'
import { HomeContentSections } from '../components/content/HomeContentSections'
import { useTranslation } from '../i18n'
import { useJourney } from '../journey'
import type { POI } from '../types'
import { BriefText, Composer } from '../components/agent/Composer'
import { CityAtHour, Film } from '../components/cinema/Film'
import { LivingPhoto } from '../components/cinema/LivingPhoto'
import { landmarks } from '../components/cinema/landmarks'

const Exhibit = lazy(() => import('../components/cinema/Exhibit'))
const City = lazy(() => import('../components/map/MapGL3DHero').then(m => ({ default: m.MapGL3DHero })))

const kinds = [
  { to: '/places?category=an-uong', photo: 'bep', Icon: Utensils, name: ['Ăn uống', 'Food'] },
  { to: '/places?category=tham-quan', photo: 'temple', Icon: Landmark, name: ['Văn hóa', 'Culture'] },
  { to: '/places?category=nature', photo: 'taodan', Icon: Trees, name: ['Thiên nhiên', 'Nature'] },
  { to: '/places?category=relaxation', photo: 'phin', Icon: Leaf, name: ['Thư giãn', 'Unwind'] },
  { to: '/places?category=cho-o', photo: 'continental', Icon: BedDouble, name: ['Lưu trú', 'Stays'] },
  { to: '/map-3d', photo: 'landmark81', Icon: Box, name: ['Bản đồ 3D', '3D map'] },
]
// `match` finds the record by name, because POI ids differ between catalog imports.
const facades = [
  { photo: 'post', match: 'buu dien trung tam', name: ['Bưu điện Trung tâm', 'Central Post Office'] },
  { photo: 'nhathoducba', match: 'nha tho duc ba', name: ['Nhà thờ Đức Bà', 'Notre-Dame'] },
  { photo: 'nhahatthanhpho', match: 'nha hat', name: ['Nhà hát Thành phố', 'Opera House'] },
  { photo: 'chobenthanh', match: 'cho ben thanh', name: ['Chợ Bến Thành', 'Ben Thanh Market'] },
  { photo: 'dinhdoclap', match: 'dinh doc lap', name: ['Dinh Độc Lập', 'Independence Palace'] },
  { photo: 'tandinh', match: 'nha tho tan dinh', name: ['Nhà thờ Tân Định', 'Tan Dinh Church'] },
]
const dishes = [
  { id: 'pho-bo', photo: 'mon-pho', name: ['Phở bò', 'Beef pho'] },
  { id: 'com-tam', photo: 'mon-com-tam', name: ['Cơm tấm', 'Broken rice'] },
  { id: 'banh-mi', photo: 'mon-banh-mi', name: ['Bánh mì', 'Banh mi'] },
  { id: 'ca-phe-sua-da', photo: 'mon-ca-phe', name: ['Cà phê sữa đá', 'Iced milk coffee'] },
]
const media = (id: string) => '/cinema/' + id + '.webp'
const plain = (text: string) => text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLowerCase()
const clock = (hour: number) => `${String(Math.floor(hour)).padStart(2, '0')}:${hour % 1 ? '30' : '00'}`
const hours = (time: string) => { const [h, m] = time.split(':').map(Number); return h + (m >= 30 ? .5 : 0) }

/** Six façades standing on one street. Addresses come from the catalog once the row is near the viewport. */
function StreetFront({ lang }: { lang: 0 | 1 }) {
  const root = useRef<HTMLDivElement>(null)
  const [places, setPlaces] = useState<POI[]>([])
  useEffect(() => {
    let alive = true
    const io = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return
      io.disconnect()
      getPOIs('citywide').then(list => { if (alive) setPlaces(list) }).catch(() => undefined)
    }, { rootMargin: '600px' })
    io.observe(root.current!)
    return () => { alive = false; io.disconnect() }
  }, [])
  return <div className="street-front" ref={root}>
    {facades.map(({ photo, match, name }) => {
      const poi = places.filter(p => plain(p.name).startsWith(match))
        .sort((a, b) => (b.address?.length ?? 0) - (a.address?.length ?? 0))[0]
      return <Link key={photo} viewTransition className={'facade facade-' + photo}
        to={poi ? '/places/' + encodeURIComponent(poi.id) : '/places?q=' + encodeURIComponent(name[0])}>
        <img src={media(photo)} loading="lazy" alt="" />
        <span className="plate">{name[lang]}</span>
        <small>{poi?.address?.split(',').slice(0, 2).join(',') ?? '\u00a0'}</small>
      </Link>
    })}
  </div>
}

/** The free window is shared journey state, so Explore and the planner open with the same hours. */
function FreeHours({ vi }: { vi: boolean }) {
  const { trip, setTrip } = useJourney()
  const open = 6, close = 23.5
  const from = Math.min(Math.max(hours(trip.startTime), open), close - 1)
  const to = Math.max(Math.min(hours(trip.endTime), close), from + 1)
  const [shown, setShown] = useState(to)
  const pct = (hour: number) => (hour - open) / (close - open) * 100 + '%'
  const length = (to - from).toLocaleString(vi ? 'vi-VN' : 'en-US')
  return <section className="home-hours">
    <CityAtHour hour={shown} />
    <div className="home-wrap free-hours">
    <h2>{vi ? 'Bạn rảnh từ mấy giờ?' : 'When are you free?'}</h2>
    <p>{vi ? 'Kéo hai đầu để đổi giờ. Khung giờ này được giữ khi bạn tìm trải nghiệm hoặc lập lịch.' : 'Drag either end to change the time. Your hours carry over to search and planning.'}</p>
    <p className="free-hours-read">
      <strong>{clock(from)}</strong> {vi ? 'đến' : 'to'} <strong>{clock(to)}</strong>
      <span>{vi ? `${length} giờ` : `${length} hours`}</span>
    </p>
    <div className="lane" style={{ '--from': pct(from), '--to': pct(to) } as CSSProperties}>
      <i aria-hidden />
      <input type="range" min={open} max={close} step=".5" value={from} aria-label={vi ? 'Giờ bắt đầu' : 'Start time'} aria-valuetext={clock(from)}
        onChange={e => { const hour = Math.min(Number(e.target.value), to - 1); setShown(hour); setTrip(t => ({ ...t, startTime: clock(hour) })) }} />
      <input type="range" min={open} max={close} step=".5" value={to} aria-label={vi ? 'Giờ kết thúc' : 'End time'} aria-valuetext={clock(to)}
        onChange={e => { const hour = Math.max(Number(e.target.value), from + 1); setShown(hour); setTrip(t => ({ ...t, endTime: clock(hour) })) }} />
    </div>
    <div className="lane-ticks" aria-hidden>{[6, 9, 12, 15, 18, 21].map(h => <span key={h} style={{ left: pct(h) }}>{h}:00</span>)}</div>
    <div className="action-row">
      <Link className="btn-plate" to="/explore">{vi ? 'Xem trải nghiệm' : 'See experiences'}</Link>
      <Link className="btn-line" to="/planner">{vi ? 'Mở trình lập lịch' : 'Open planner'}</Link>
    </div>
    </div>
  </section>
}

export function HomePage() {
  const { locale } = useTranslation()
  const vi = locale === 'vi'
  const lang = vi ? 0 : 1
  const tr = (vn: string, en: string) => vi ? vn : en
  const navigate = useNavigate()
  const [prompt, setPrompt] = useState('')
  const [model, setModel] = useState('bitexco')
  const [view, setView] = useState<'poster' | 'object' | 'city' | 'globe'>('poster')
  const sample = tr('Sài Gòn 2 ngày, 3 triệu, 2 người, thích cafe và lịch sử', 'Saigon 2 days, 3 million VND, 2 people, coffee and history')
  const tries = vi
    ? ['Cuối tuần, 2 người, món ăn địa phương', '1 ngày đi xe máy, 800k', 'Gia đình 4 người, công viên và bảo tàng']
    : ['Weekend, 2 people, street food', '1 day by motorbike, 800k', 'Family of 4 people, parks and museums']
  const route = (q: string) => '/chat?mode=workspace' + (q ? '&prompt=' + encodeURIComponent(q) : '')

  return <div className="home">
    <section className="hero" aria-label={tr('Khám phá thành phố', 'Discover the city')}>
      <Film name="hoang-hon" vi={vi} eager />
      <div className="hero-text">
        <h1>{tr('Sài Gòn', 'Saigon')}</h1>
        <p>{tr('Cho biết số ngày, ngân sách và sở thích. Bạn nhận lịch trình từng chặng kèm bản đồ.', 'Share your days, budget and interests. Get a stop-by-stop itinerary with a map.')}</p>
        <Composer value={prompt} onChange={setPrompt} onSubmit={() => navigate(route(prompt.trim()))}
          label={tr('Mô tả chuyến đi', 'Describe your trip')} submit={tr('Lên lịch', 'Plan trip')}
          placeholder={tr('Bạn đi mấy ngày, mấy người, chi bao nhiêu, thích gì?', 'How many days, how many people, what budget, what do you like?')} />
        <div className="hero-tries" role="group" aria-label={tr('Câu mẫu', 'Examples')}>
          {tries.map(text => <button key={text} type="button" onClick={() => setPrompt(text)}>{text}</button>)}
        </div>
      </div>
    </section>
    <nav className="kinds" aria-label={tr('Khám phá theo chủ đề', 'Browse by kind')}>
      {kinds.map(({ to, photo, Icon, name }) => <Link key={to} to={to} viewTransition>
        <img src={media(photo)} alt="" />
        <Icon size={26} strokeWidth={1.8} aria-hidden /><span>{name[lang]}</span>
      </Link>)}
    </nav>
    <SiteNotice />
    <EmailVerificationBanner />

    <section id="heritage" className="home-street">
      <div className="home-wrap home-head">
        <h2>{tr('Sáu mặt tiền nên ghé trước', 'Six façades to see first')}</h2>
        <Link className="btn-line" to="/places">{tr('Tất cả địa điểm', 'All places')}</Link>
      </div>
      <StreetFront lang={lang} />
    </section>

    <FreeHours vi={vi} />

    <section id="studio" className="home-models">
      <div className="home-wrap">
        <div className="home-head">
          <h2>{tr('Xoay thử một công trình', 'Turn a landmark around')}</h2>
          <Link className="btn-line" to={'/map-3d?landmark=' + model}>{tr('Mở bản đồ 3D', 'Open 3D map')}</Link>
        </div>
        <div className="models-grid">
          <div className="signpost" role="group" aria-label={tr('Chọn công trình', 'Choose a landmark')}>
            {Object.entries(landmarks).map(([key, labels]) =>
              <button key={key} type="button" className="plate" data-hue={landmarkHue[key]} aria-pressed={key === model && view !== 'city' && view !== 'globe'}
                onClick={() => { setModel(key); setView('object') }}>{labels[lang]}</button>)}
          </div>
          <div className="models-stage">
            {view === 'poster'
              ? <button type="button" className="models-poster" onClick={() => setView('object')}>
                  <img src={media(model)} alt="" loading="lazy" />
                  <span className="btn-mark"><Box size={18} aria-hidden />{tr('Xem mô hình 3D', 'View 3D model')}</span>
                </button>
              : <Suspense fallback={<div className="nx-skeleton" />}>
                  {view === 'city' ? <City /> : <Exhibit id={model} globe={view === 'globe'} vi={vi} />}
                </Suspense>}
          </div>
          <div className="segmented" role="group" aria-label={tr('Chế độ xem', 'View mode')}>
            {([['object', tr('Địa danh', 'Landmark')], ['city', tr('Thành phố', 'City')], ['globe', tr('Địa cầu', 'Globe')]] as const).map(([key, label]) =>
              <button key={key} type="button" onClick={() => setView(key)} aria-pressed={view === key}>{label}</button>)}
            {view !== 'poster' && <button type="button" onClick={() => setView('poster')}>{tr('Đóng 3D', 'Close 3D')}</button>}
          </div>
        </div>
      </div>
    </section>

    <section className="home-ask">
      <LivingPhoto src={media('saigon-sm')} rain focus={[.55, .3]} />
      <div className="home-wrap">
        <h2>{tr('Viết một câu là đủ', 'One sentence is enough')}</h2>
        <Link to={route(sample)} className="ask-line"><BriefText text={sample} /></Link>
        <p>{tr('Mỗi màu là một chi tiết trợ lý đọc được: ngày, ngân sách, số người, sở thích. Bấm để thử câu này.', 'Each colour is a detail the assistant can read: days, budget, people, interests. Tap to try it.')}</p>
        <Link to="/directions" className="btn-line">{tr('Hoặc chỉ cần tìm đường', 'Or just get directions')}</Link>
      </div>
    </section>

    <section className="home-food">
      <div className="home-wrap home-head">
        <h2>{tr('Ăn gì hôm nay', 'What to eat today')}</h2>
        <Link className="btn-line" to="/cuisine">{tr('Xem từng món', 'Explore the dishes')}</Link>
      </div>
      <div className="food-row">
        {dishes.map(({ id, photo, name }) => <Link key={id} to={'/cuisine#' + id}>
          <div><img src={media(photo)} alt="" loading="lazy" /></div>
          <strong>{name[lang]}</strong>
        </Link>)}
      </div>
    </section>

    <div className="home-wrap home-cms"><HomeContentSections /></div>
    <a className="photo-credits" href="/cinema/credits.html">{tr('Nguồn ảnh và giấy phép', 'Photography and licenses')}</a>
  </div>
}
