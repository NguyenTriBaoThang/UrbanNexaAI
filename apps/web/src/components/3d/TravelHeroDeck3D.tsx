import { useState } from 'react'
import { ArrowUpRight, Compass, Layers, MapPin, Navigation } from 'lucide-react'
import { Link } from 'react-router-dom'
import { TiltCard3D } from './TiltCard3D'

export interface HeroPostcardStop {
  id: string
  name: string
  area: string
  photoUrl: string
  tagVi: string
  tagEn: string
}

const DEFAULT_STOPS: HeroPostcardStop[] = [
  {
    id: 'sai-gon-cong-vien-ben-bach-dang',
    name: 'Công viên Bến Bạch Đằng',
    area: 'Ven sông Quận 1',
    photoUrl: '/images/places/district1/way_472074784.jpg',
    tagVi: 'Hoàng hôn ven sông',
    tagEn: 'Riverside Sunset',
  },
  {
    id: 'sai-gon-buu-dien-trung-tam-sai-gon',
    name: 'Bưu điện Trung tâm Sài Gòn',
    area: 'Công xã Paris, Quận 1',
    photoUrl: '/images/places/district1/way_39514793.jpg',
    tagVi: 'Kiến trúc Đông Dương',
    tagEn: 'Indochine Heritage',
  },
  {
    id: 'sai-gon-nha-tho-duc-ba-sai-gon',
    name: 'Nhà thờ Đức Bà Sài Gòn',
    area: 'Trung tâm Quận 1',
    photoUrl: '/images/places/district1/way_801950766.jpg',
    tagVi: 'Biểu tượng Sài Gòn',
    tagEn: 'Saigon Landmark',
  },
]

interface TravelHeroDeck3DProps {
  isVi: boolean
  stops?: HeroPostcardStop[]
}

export function TravelHeroDeck3D({ isVi, stops }: TravelHeroDeck3DProps) {
  const deck = stops && stops.length >= 2 ? stops.slice(0, 3) : DEFAULT_STOPS
  const [activeIndex, setActiveIndex] = useState(0)
  const current = deck[activeIndex % deck.length]
  const nextCard = deck[(activeIndex + 1) % deck.length]

  return (
    <div className="hero-3d-deck-stage" aria-label={isVi ? 'Bưu thiếp Sài Gòn 3D' : '3D Saigon Postcard'}>
      {/* Ambient 3D Gyroscope Compass Ring behind postcard */}
      <div className="hero-3d-compass-halo" aria-hidden="true">
        <div className="hero-3d-compass-ring ring-outer" />
        <div className="hero-3d-compass-ring ring-inner" />
      </div>

      {/* Back stacked postcard for real multi-plane depth */}
      <div
        className="hero-3d-back-postcard"
        aria-hidden="true"
        onClick={() => setActiveIndex((prev) => (prev + 1) % deck.length)}
      >
        <img src={nextCard.photoUrl} alt="" className="hero-3d-back-img" loading="lazy" />
        <div className="hero-3d-back-shade" />
      </div>

      {/* Foreground interactive 3D Postcard */}
      <TiltCard3D maxTilt={10} scale={1.02} elevation="dramatic" className="hero-3d-front-postcard">
        {/* Floating Top-Right 3D Compass Stamp (translateZ 44px) */}
        <div className="hero-3d-floating-compass travel-depth-z3">
          <Compass size={16} className="compass-spin-slow" aria-hidden="true" />
          <span>10.77°N · 106.70°E</span>
        </div>

        {/* Postcard Photo Frame */}
        <div className="hero-3d-postcard-media">
          <img
            src={current.photoUrl}
            alt={current.name}
            className="hero-3d-postcard-img"
            loading="eager"
          />
          <div className="hero-3d-postcard-vignette" />
          <span className="hero-3d-postcard-stamp travel-depth-z2">
            {isVi ? current.tagVi : current.tagEn}
          </span>
        </div>

        {/* Postcard Perforated Boarding Pass Footer */}
        <div className="hero-3d-postcard-body travel-depth-z1">
          <div className="hero-3d-postcard-meta">
            <span className="hero-3d-postcard-code">SGN · 0{activeIndex + 1}</span>
            <div className="hero-3d-dots" role="tablist" aria-label={isVi ? 'Chọn bưu thiếp' : 'Switch postcard'}>
              {deck.map((item, idx) => (
                <button
                  key={item.id}
                  type="button"
                  role="tab"
                  aria-selected={idx === activeIndex}
                  aria-label={item.name}
                  className={`hero-3d-dot ${idx === activeIndex ? 'active' : ''}`}
                  onClick={(e) => {
                    e.preventDefault()
                    e.stopPropagation()
                    setActiveIndex(idx)
                  }}
                />
              ))}
            </div>
          </div>

          <Link to={`/places/${encodeURIComponent(current.id)}`} className="hero-3d-postcard-title-link">
            <h3 className="hero-3d-postcard-title">{current.name}</h3>
            <span className="hero-3d-postcard-go" aria-hidden="true">
              <ArrowUpRight size={15} />
            </span>
          </Link>

          <p className="hero-3d-postcard-area">
            <MapPin size={13} aria-hidden="true" />
            <span>{current.area}</span>
          </p>

          <div className="hero-3d-ticket-divider" aria-hidden="true" />

          <div className="hero-3d-quick-links">
            <Link to="/map-3d" className="hero-3d-mini-pill">
              <Layers size={13} aria-hidden="true" />
              <span>{isVi ? 'Bản đồ 3D' : '3D City'}</span>
            </Link>
            <Link
              to={`/directions?dest=${encodeURIComponent(current.id)}`}
              className="hero-3d-mini-pill accent"
            >
              <Navigation size={13} aria-hidden="true" />
              <span>{isVi ? 'Chỉ đường' : 'Directions'}</span>
            </Link>
          </div>
        </div>
      </TiltCard3D>
    </div>
  )
}
