import { lazy, Suspense, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowDown, ArrowLeft, ArrowRight, ArrowUpRight, Box, Map, MapPin, Sparkles } from 'lucide-react'
import { getPOI } from '../api/client'
import { SiteNotice } from '../components/common/SiteNotice'
import { EmailVerificationBanner } from '../components/account/EmailVerificationBanner'
import { HomeContentSections } from '../components/content/HomeContentSections'
import { useTranslation } from '../i18n'
import type { Experience } from '../types'
import { landmarks } from '../components/cinema/landmarks'

const Exhibit = lazy(() => import('../components/cinema/Exhibit'))
const City = lazy(() => import('../components/map/MapGL3DHero').then(m => ({ default: m.MapGL3DHero })))

const frames = [
  { photo: 'saigon', id: 'bitexco', label: ['Sài Gòn về đêm', 'Saigon at night'] },
  { photo: 'river', id: 'landmark81', label: ['Chiều trên sông', 'Blue hour on the river'] },
  { photo: 'post', id: 'post', label: ['Bưu điện Trung tâm', 'Central Post Office'] },
]
const heritage = [
  ['post', 'buu-dien-trung-tam-sai-gon', 'Bưu điện Trung tâm', 'Central Post Office'],
  ['chobenthanh', 'cho-ben-thanh', 'Chợ Bến Thành', 'Ben Thanh Market'],
  ['dinhdoclap', 'dinh-doc-lap', 'Dinh Độc Lập', 'Independence Palace'],
] as const
const media = (id: string) => '/cinema/' + id + '.webp'
const place = (slug: string) => '/places/sai-gon-' + slug

function VisitList({ vi }: { vi: boolean }) {
  const root = useRef<HTMLDivElement>(null)
  const [items, setItems] = useState<(Experience & { photo: string })[] | null>(null)
  useEffect(() => {
    let alive = true
    const io = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return
      io.disconnect()
      void Promise.allSettled(heritage.map(async ([photo, slug]) => {
        const poi = await getPOI('sai-gon-' + slug)
        return poi.experiences.slice(0, 1).map(x => ({ ...x, photo }))
      })).then(results => {
        if (alive) setItems(results.flatMap(r => r.status === 'fulfilled' ? r.value : []))
      })
    }, { rootMargin: '850px' })
    io.observe(root.current!)
    return () => { alive = false; io.disconnect() }
  }, [])
  return <div ref={root} className="folio-list" aria-busy={!items}>
    {!items && <div className="nx-skeleton" />}
    {items?.length === 0 && <p role="status">{vi ? 'Chưa tải được trải nghiệm tại các điểm này.' : 'No experiences available at these stops.'}</p>}
    {items?.map(x => <Link key={x.id} to={'/experiences/' + encodeURIComponent(x.id)}>
      <img src={media(x.photo)} width="100" height="72" loading="lazy" alt="" />
      <strong>{x.name}</strong>
      <span>{x.duration_min} {vi ? 'phút' : 'min'}</span>
      <ArrowUpRight aria-hidden />
    </Link>)}
    <Link className="folio-line" to="/explore">{vi ? 'Xem tất cả trải nghiệm' : 'See all experiences'} <ArrowRight /></Link>
  </div>
}

export function HomePage() {
  const { locale } = useTranslation()
  const vi = locale === 'vi'
  const tr = (vn: string, en: string) => vi ? vn : en
  const navigate = useNavigate()
  const [frame, setFrame] = useState(0)
  const [model, setModel] = useState('bitexco')
  const [view, setView] = useState<'poster' | 'object' | 'city' | 'globe'>('poster')
  const root = useRef<HTMLDivElement>(null)
  const hero = useRef<HTMLElement>(null)
  const selected = frames[frame]
  const prompt = tr('Sài Gòn 2 ngày, 3 triệu, 2 người, thích cafe và lịch sử', 'Saigon 2 days, 3M VND, 2 people, love coffee and history')
  const route = (q: string) => '/chat?mode=workspace' + (q ? '&prompt=' + encodeURIComponent(q) : '')
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const q = String(new FormData(e.currentTarget).get('prompt') || '').trim()
    navigate(route(q))
  }
  useEffect(() => {
    const reduce = matchMedia('(prefers-reduced-motion: reduce)')
    const el = hero.current!
    let raf = 0
    function scroll() {
      if (raf) return
      raf = requestAnimationFrame(() => {
        raf = 0
        const y = window.scrollY
        el.style.setProperty('--shift', reduce.matches ? '0px' : Math.min(el.offsetHeight, y) * .12 + 'px')
        document.documentElement.toggleAttribute('data-cover', y < 36)
      })
    }
    scroll()
    window.addEventListener('scroll', scroll, { passive: true })
    reduce.addEventListener('change', scroll)
    const io = new IntersectionObserver(entries => {
      for (const entry of entries) if (entry.isIntersecting) {
        entry.target.classList.add('nx-entered')
        io.unobserve(entry.target)
      }
    }, { threshold: .04 })
    root.current!.querySelectorAll('[data-reveal]').forEach(t => io.observe(t))
    return () => {
      io.disconnect()
      cancelAnimationFrame(raf)
      window.removeEventListener('scroll', scroll)
      reduce.removeEventListener('change', scroll)
      document.documentElement.removeAttribute('data-cover')
    }
  }, [])
  const openModel = (id: string) => {
    setModel(id)
    setView('object')
    document.getElementById('studio')?.focus({ preventScroll: true })
    document.getElementById('studio')?.scrollIntoView({ block: 'start' })
  }
  const pick = (n: number) => setFrame((n + frames.length) % frames.length)
  return <div className="folio" ref={root}>
    <section className="cover" ref={hero} aria-label={tr('Khám phá thành phố','Discover the city')}>
      <div className="cover-pan">
        <picture key={selected.id} className={'cover-image angle-' + selected.id}>
          {frame !== 2 && <source media="(max-width: 760px)" srcSet={media(selected.photo + '-sm')} />}
          <img src={media(selected.photo)} alt={selected.label[vi ? 0 : 1]} fetchPriority="high" />
        </picture>
      </div>
      <div className="cover-shade" />
      <div className="cover-copy">
        <div className="folio-eyebrow"><span />{tr('Thành phố Hồ Chí Minh','Ho Chi Minh City')} <b>✦</b> {tr('Việt Nam','Vietnam')}</div>
        <h1>{vi ? 'Sài ' : 'Sai'}<em>{vi ? 'Gòn' : 'gon'}</em></h1>
        <p>{tr('Khám phá thành phố qua bản đồ 3D và lên lịch trình riêng cùng trợ lý AI.', 'Explore the city in 3D and let your AI travel concierge plan a journey around you.')}</p>
        <form className="cover-search" onSubmit={submit}>
          <Sparkles size={22} aria-hidden />
          <input type="text" name="prompt" maxLength={2000} autoComplete="off" aria-label={tr('Mô tả chuyến đi','Describe your trip')} placeholder={tr('Bạn muốn khám phá điều gì?', 'What would you like to explore?')} />
          <button type="submit" aria-label={tr('Lên lịch với AI','Plan with AI')}><span>{tr('Lên lịch AI','Plan with AI')}</span><ArrowRight size={19}/></button>
        </form>
        <div className="cover-shortcuts">
          <Link to="/map-3d"><Box size={17}/>{tr('Bản đồ 3D','3D map')}</Link>
          <Link to="/explore"><MapPin size={17}/>{tr('Trải nghiệm','Experiences')}</Link>
        </div>
      </div>
      {frame === 0 && <button className="cover-pin" onClick={() => openModel('bitexco')} aria-label={tr('Xem tháp Bitexco trong 3D','View Bitexco in 3D')}>
        <i /><span>Bitexco <ArrowUpRight size={14}/></span>
      </button>}
      <div className="cover-controls">
        <a href="#heritage" className="cover-scroll"><span><ArrowDown size={17}/></span>{tr('Cuộn để khám phá','Scroll to discover')}</a>
        <div className="film-controls">
          <span className="film-caption" aria-live="polite">{selected.label[vi ? 0 : 1]}</span>
          <span className="film-counter">0{frame + 1} <i><b style={{ width: (frame + 1) / frames.length * 100 + '%' }} /></i> 03</span>
          <button onClick={() => pick(frame - 1)} aria-label={tr('Ảnh trước','Previous photo')}><ArrowLeft size={19}/></button>
          <button onClick={() => pick(frame + 1)} aria-label={tr('Ảnh tiếp theo','Next photo')}><ArrowRight size={19}/></button>
        </div>
      </div>
    </section>
    <SiteNotice />
    <EmailVerificationBanner />
    <section id="heritage" className="folio-page" data-reveal>
      <div className="folio-eyebrow">02 / {tr('Văn hóa và di sản','Culture and heritage')}</div>
      <div className="folio-head"><h2>{tr('Dấu xưa ', 'Heritage ')}<em>{tr('giữa phố.', 'in the city.')}</em></h2>
        <Link className="folio-line" to="/places">{tr('Tất cả địa điểm','All places')} <ArrowUpRight /></Link>
      </div>
      <div className="print-grid">
        {heritage.map(([photo, slug, vn, en], i) => <Link key={slug} to={place(slug)}>
          <div><img src={media(photo)} loading="lazy" alt="" width="780" height="540"/></div>
          <span>0{i + 1}</span><strong>{tr(vn, en)}</strong><ArrowUpRight size={19}/>
        </Link>)}
      </div>
    </section>
    <section id="studio" className="folio-studio" tabIndex={-1} data-reveal>
      <div className="folio-page">
        <div className="folio-eyebrow">03 / {tr('Không gian 3D','Spatial explorer')}</div>
        <div className="folio-head"><h2>{tr('Đổi ', 'A new ')}<em>{tr('góc nhìn.', 'perspective.')}</em></h2>
          <Link className="folio-line" to={'/map-3d?landmark=' + model}>{tr('Mở bản đồ 3D','Open 3D map')} <ArrowUpRight /></Link></div>
        <div className="studio-tools">
          {([['object',tr('Địa danh','Landmarks')],['city',tr('Thành phố','City')],['globe',tr('Địa cầu','Globe')]] as const).map(([key,label]) =>
            <button key={key} onClick={() => setView(key)} aria-pressed={view === key}>{label}</button>)}
          {view !== 'poster' && <button onClick={() => setView('poster')}>{tr('Đóng 3D','Close 3D')}</button>}
        </div>
        <div className="studio-window">
          {view === 'poster' ? <button className="studio-poster" onClick={() => setView('object')}>
            <img src={media(model)} alt="" loading="lazy" /><span><Box/> {tr('Xem mô hình','View model')} · {landmarks[model][vi ? 0 : 1]}</span>
          </button> : <Suspense fallback={<div className="nx-skeleton"/>}>
            {view === 'city' ? <City /> : <Exhibit id={model} globe={view === 'globe'} vi={vi} />}
          </Suspense>}
        </div>
        <div className="model-strip">{Object.entries(landmarks).map(([key,labels]) =>
          <button key={key} aria-pressed={key === model && (view === 'object' || view === 'poster')} onClick={() => { setModel(key); setView('object') }}>
            <img loading="lazy" src={media(key)} width={60} height={56} alt=""/>{labels[vi ? 0 : 1]}</button>)}</div>
      </div>
    </section>
    <section className="folio-page folio-pair" data-reveal>
      <div><div className="folio-eyebrow">04 / {tr('Trợ lý du lịch','Travel concierge')}</div>
        <h2>{tr('Kể chuyện ','Tell us ')}<em>{tr('chuyến đi.', 'your plans.')}</em></h2>
        <p>{tr('Chọn số ngày, sở thích và ngân sách cho cả nhóm. Hãy thử một yêu cầu rồi chỉnh lại trước khi gửi.', 'Share your dates, interests and group budget. Try this prompt and edit it before sending.')}</p>
        <Link to={route(prompt)} className="prompt-paper">“{prompt}” <ArrowUpRight /></Link></div>
      <div><div className="folio-eyebrow">05 / {tr('Lịch trình thông minh','Smart itinerary')}</div>
        <h2>{tr('Chọn nhịp ','Find your ')}<em>{tr('riêng.', 'pace.')}</em></h2>
        <p>{tr('Kiểm tra khung giờ còn chỗ, chi phí và thời gian giữa các điểm. Thay đổi kế hoạch ngay trên bản đồ.', 'Review available times, costs and travel between stops. Adjust your plan right on the map.')}</p>
        <Link to="/planner" className="folio-line">{tr('Mở trình lập lịch','Open planner')} <ArrowUpRight /></Link>
        <Link to="/directions" className="folio-line"><Map size={17}/> {tr('Tìm đường','Directions')}</Link></div>
    </section>
    <section className="folio-page folio-real" data-reveal>
      <div className="folio-eyebrow">06 / {tr('Trải nghiệm địa phương','Local experiences')}</div>
      <h2>{tr('Ghé thăm ', 'Take a ')}<em>{tr('Sài Gòn.', 'closer look.')}</em></h2>
      <VisitList vi={vi} />
      <HomeContentSections />
    </section>
    <section className="folio-end" data-reveal>
      <img src={media('river')} alt="" loading="lazy" />
      <div className="folio-eyebrow">07 / {tr('Cẩm nang thành phố','City journal')}</div>
      <h2>Explore beyond <em>the map.</em></h2>
      <Link className="folio-line" to="/guides">{tr('Đọc cẩm nang','Read the guides')} <ArrowUpRight /></Link>
    </section>
    <a className="folio-credits" href="/cinema/credits.html">{tr('Nguồn ảnh và giấy phép','Photography and licenses')}</a>
  </div>
}
