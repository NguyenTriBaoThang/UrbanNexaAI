import { useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  ArrowRight,
  ArrowUpRight,
  Coffee,
  Compass,
  Landmark,
  Layers,
  MapPin,
  Navigation,
  Sparkles,
} from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { getPOIs } from '../api/client'
import { TiltCard3D } from '../components/3d/TiltCard3D'
import { TravelHeroDeck3D, type HeroPostcardStop } from '../components/3d/TravelHeroDeck3D'
import { HomeContentSections } from '../components/content/HomeContentSections'
import { MapGL3DHero } from '../components/map/MapGL3DHero'
import { useTranslation } from '../i18n'
import type { POI } from '../types'

const HERO_PRIMARY_IMAGE = '/images/saigon-sunset-hero.jpg'
const HERO_SECONDARY_IMAGE = '/images/places/district1/way_472074784.jpg'
const HERO_FALLBACK_IMAGE = '/banner.jpg'

const FEATURED_PLACE_IDS = [
  'sai-gon-cong-vien-ben-bach-dang',
  'sai-gon-buu-dien-trung-tam-sai-gon',
  'sai-gon-nha-tho-duc-ba-sai-gon',
  'sai-gon-dinh-doc-lap',
  'sai-gon-cho-ben-thanh',
  'sai-gon-bao-tang-my-thuat-thanh-pho-ho-chi-minh',
]

type HomePlaceItem = Pick<POI, 'id' | 'name' | 'category' | 'district' | 'image_urls'> &
  Partial<Pick<POI, 'address' | 'details'>>

// Exact records from the existing Saigon POI database used while /api/pois loads or if offline.
const CATALOG_SEED_PLACES: HomePlaceItem[] = [
  {
    id: 'sai-gon-cong-vien-ben-bach-dang',
    name: 'Công viên Bến Bạch Đằng',
    category: 'tham-quan',
    district: 'Quận 1, TP.HCM',
    image_urls: ['/images/places/district1/way_472074784.jpg'],
  },
  {
    id: 'sai-gon-buu-dien-trung-tam-sai-gon',
    name: 'Bưu điện Trung tâm Sài Gòn',
    category: 'tham-quan',
    district: 'Quận 1, TP.HCM',
    image_urls: ['/images/places/district1/way_39514793.jpg'],
  },
  {
    id: 'sai-gon-nha-tho-duc-ba-sai-gon',
    name: 'Nhà thờ Đức Bà Sài Gòn',
    category: 'tham-quan',
    district: 'Quận 1, TP.HCM',
    image_urls: ['/images/places/district1/way_801950766.jpg'],
  },
  {
    id: 'sai-gon-dinh-doc-lap',
    name: 'Dinh Độc Lập',
    category: 'tham-quan',
    district: 'Quận 1, TP.HCM',
    image_urls: ['/images/places/district1/way_39598493.jpg'],
  },
  {
    id: 'sai-gon-cho-ben-thanh',
    name: 'Chợ Bến Thành',
    category: 'tham-quan',
    district: 'Quận 1, TP.HCM',
    image_urls: ['/images/places/district1/way_39514795.jpg'],
  },
  {
    id: 'sai-gon-bao-tang-my-thuat-thanh-pho-ho-chi-minh',
    name: 'Bảo tàng Mỹ thuật Thành phố Hồ Chí Minh',
    category: 'tham-quan',
    district: 'Quận 1, TP.HCM',
    image_urls: ['/images/places/district1/way_802157425.jpg'],
  },
]

const CATEGORY_SLUG_MAP: Record<string, string> = {
  heritage: 'culture',
  local_life: 'tham-quan',
  accommodation: 'cho-o',
}

function getVerifiedPlacePhoto(place: Pick<HomePlaceItem, 'image_urls' | 'details'>): string | null {
  const localFromDetails = place.details?.images?.find(
    (img) => img.local_url && img.local_url.startsWith('/images/places/')
  )?.local_url
  if (localFromDetails) return localFromDetails

  const localFromUrls = place.image_urls?.find((url) => url.startsWith('/images/places/'))
  if (localFromUrls) return localFromUrls

  const detailPhoto = place.details?.images?.find((img) => img.local_url || img.url)
  if (detailPhoto) return detailPhoto.local_url || detailPhoto.url || null

  return place.image_urls?.[0] ?? null
}

export function HomePage() {
  const { t, locale } = useTranslation()
  const navigate = useNavigate()
  const isVi = locale === 'vi'

  const [promptDraft, setPromptDraft] = useState('')
  const [heroSrc, setHeroSrc] = useState(HERO_PRIMARY_IMAGE)
  const [places, setPlaces] = useState<HomePlaceItem[]>(CATALOG_SEED_PLACES)

  useEffect(() => {
    let active = true
    getPOIs('citywide')
      .then((rows) => {
        if (!active || !Array.isArray(rows) || rows.length === 0) return
        setPlaces(rows)
      })
      .catch(() => {
        // Keep existing Saigon catalog seed places if API is unreachable
      })
    return () => {
      active = false
    }
  }, [])

  const featuredPlaces = useMemo(() => {
    const withRealLocalPhoto = places.filter((place) => {
      const photo = getVerifiedPlacePhoto(place)
      return Boolean(photo && photo.startsWith('/images/places/'))
    })
    const pool =
      withRealLocalPhoto.length >= 6
        ? withRealLocalPhoto
        : places.filter((p) => Boolean(getVerifiedPlacePhoto(p)))

    const byId = new Map(pool.map((place) => [place.id, place]))
    const picked: typeof pool = []
    for (const id of FEATURED_PLACE_IDS) {
      const match = byId.get(id)
      if (match) picked.push(match)
    }
    for (const place of pool) {
      if (picked.length >= 6) break
      if (!picked.some((item) => item.id === place.id)) {
        picked.push(place)
      }
    }
    return picked.slice(0, 6)
  }, [places])

  const categoryLabel = (slug: string) => {
    const normalized = CATEGORY_SLUG_MAP[slug] ?? slug
    const key = `places.meta.${normalized}`
    const translated = t(key)
    return translated === key ? slug : translated
  }

  const heroPostcardStops = useMemo<HeroPostcardStop[]>(() => {
    return featuredPlaces.slice(0, 3).map((place, idx) => ({
      id: place.id,
      name: place.name,
      area: place.district || place.address || (isVi ? 'Trung tâm Sài Gòn' : 'Central Saigon'),
      photoUrl: getVerifiedPlacePhoto(place) || CATALOG_SEED_PLACES[idx]?.image_urls?.[0] || HERO_SECONDARY_IMAGE,
      tagVi: categoryLabel(place.category),
      tagEn: categoryLabel(place.category),
    }))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [featuredPlaces, isVi])

  const curatedTrails = useMemo(
    () => [
      {
        code: 'SGN · 01',
        to: '/places',
        photo: '/images/places/district1/way_39514793.jpg',
        Icon: Landmark,
        title: isVi ? 'Di sản & Kiến trúc' : 'Heritage & Architecture',
        desc: isVi
          ? 'Dạo bước qua Bưu điện Trung tâm, Nhà thờ Đức Bà và những dinh thự trăm năm.'
          : 'Stroll past the Central Post Office, Notre-Dame, and century-old landmarks.',
        cta: isVi ? 'Mở cẩm nang địa điểm' : 'Browse landmarks',
      },
      {
        code: 'SGN · 02',
        to: '/explore?intent=food',
        photo: '/images/places/district1/way_39514795.jpg',
        Icon: Coffee,
        title: isVi ? 'Cà phê Hẻm & Ẩm thực' : 'Alley Cafés & Street Food',
        desc: isVi
          ? 'Khám phá góc cà phê vợt, chợ truyền thống và hương vị bản địa đúng khung giờ.'
          : 'Uncover hidden courtyard cafés, bustling markets, and local flavors by time slot.',
        cta: isVi ? 'Khám phá trải nghiệm' : 'Explore flavors',
      },
      {
        code: 'SGN · 03',
        to: '/map-3d',
        photo: '/images/places/district1/way_472074784.jpg',
        Icon: Layers,
        title: isVi ? 'Không gian Đô thị 3D' : '3D Skyline & Riverfront',
        desc: isVi
          ? 'Xoay góc nhìn 3D ven sông Bạch Đằng, quan sát khối công trình và các trạm dừng.'
          : 'Tilt and orbit Saigon’s 3D riverfront skyline and landmark extrusions.',
        cta: isVi ? 'Trải nghiệm Bản đồ 3D' : 'Launch 3D Map',
      },
      {
        code: 'SGN · 04',
        to: '/directions',
        photo: '/images/places/district1/way_39598493.jpg',
        Icon: Navigation,
        title: isVi ? 'Lộ trình & Ghé Ngang' : 'Smart Routes & Detours',
        desc: isVi
          ? 'Tìm đường theo mạng giao thông thật và gợi ý điểm ghé thú vị dọc hành trình.'
          : 'Get real street-network directions and discover low-detour stops along your way.',
        cta: isVi ? 'Mở Studio tìm đường' : 'Plan route',
      },
    ],
    [isVi]
  )

  const handlePromptSubmit = (event: FormEvent) => {
    event.preventDefault()
    const trimmed = promptDraft.trim()
    navigate(trimmed ? `/chat?prompt=${encodeURIComponent(trimmed)}` : '/chat')
  }

  const quickSuggestions = isVi
    ? ['Cà phê hẻm', 'Đi bộ ngắm kiến trúc', 'Hoàng hôn Bạch Đằng']
    : ['Alley cafés', 'Architecture walk', 'Bạch Đằng sunset']

  const promptPlaceholder = isVi
    ? 'Mình có 3 tiếng ở trung tâm, nên đi đâu?'
    : 'I have 3 hours downtown, where should I go?'

  const promptButtonLabel = isVi ? 'Gợi ý lịch trình' : 'Suggest itinerary'

  return (
    <div className="saigon-home">
      {/* 1. Wide Saigon Riverside Sunset Hero + 3D Floating Postcard Deck */}
      <section className="saigon-hero" aria-labelledby="saigon-hero-heading">
        <img
          src={heroSrc}
          alt={isVi ? 'Hoàng hôn ven sông Sài Gòn nhìn về trung tâm và Bến Bạch Đằng' : 'Saigon riverside sunset skyline'}
          className="saigon-hero-photo"
          loading="eager"
          onError={() => {
            setHeroSrc((prev) => (prev === HERO_PRIMARY_IMAGE ? HERO_SECONDARY_IMAGE : HERO_FALLBACK_IMAGE))
          }}
        />
        <div className="saigon-hero-atmosphere" />
        <div className="saigon-hero-gradient" />

        <div className="saigon-hero-content">
          <span className="saigon-hero-kicker">
            <Compass size={14} aria-hidden="true" />
            <span>{isVi ? 'Cẩm nang khám phá Sài Gòn · Không gian 3D' : 'Saigon City Guide · 3D Space'}</span>
          </span>

          <h1 id="saigon-hero-heading" className="saigon-hero-title">
            {isVi ? 'Hôm nay, mình đi đâu ở Sài Gòn?' : 'Where should we explore in Saigon today?'}
          </h1>

          <p className="saigon-hero-desc">
            {isVi
              ? 'Từ cà phê trong hẻm đến chuyến dạo ven sông, tìm một hành trình vừa với thời gian và ngân sách của bạn.'
              : 'From hidden alley cafés to riverside evening strolls, find an itinerary that fits your time and budget.'}
          </p>

          <form
            className="hero-ai-prompt-bar"
            onSubmit={handlePromptSubmit}
            aria-label={promptButtonLabel}
          >
            <input
              type="text"
              className="hero-ai-prompt-input"
              value={promptDraft}
              onChange={(e) => setPromptDraft(e.target.value)}
              placeholder={promptPlaceholder}
              aria-label={promptPlaceholder}
            />
            <button type="submit" className="saigon-hero-submit">
              <Sparkles size={16} aria-hidden="true" />
              <span>{promptButtonLabel}</span>
            </button>
          </form>

          <div className="saigon-quick-chips" role="group" aria-label={isVi ? 'Gợi ý nhanh' : 'Quick ideas'}>
            {quickSuggestions.map((idea) => (
              <button
                key={idea}
                type="button"
                className="saigon-quick-chip"
                onClick={() => navigate(`/chat?prompt=${encodeURIComponent(idea)}`)}
              >
                {idea}
              </button>
            ))}
          </div>
        </div>

        {/* Interactive 3D Saigon Postcard & Gyroscope Compass Deck (Desktop) */}
        <TravelHeroDeck3D isVi={isVi} stops={heroPostcardStops} />
      </section>

      {/* 2. Curated 3D Travel Moods & Trails */}
      <section className="saigon-section" aria-labelledby="saigon-trails-heading">
        <div className="saigon-section-head">
          <div>
            <span className="saigon-eyebrow">
              {isVi ? 'Chủ đề du ngoạn 3D' : '3D Travel Trails'}
            </span>
            <h2 id="saigon-trails-heading" className="saigon-section-title">
              {isVi ? 'Hành trình theo cảm hứng' : 'Curated Saigon Trails'}
            </h2>
          </div>

          <Link to="/planner" className="saigon-section-link">
            <span>{isVi ? 'Tự thiết kế lịch trình' : 'Build custom trip'}</span>
            <ArrowRight size={16} aria-hidden="true" />
          </Link>
        </div>

        <div className="saigon-trails-grid">
          {curatedTrails.map((trail) => {
            const Icon = trail.Icon
            return (
              <TiltCard3D key={trail.code} maxTilt={8} scale={1.02} className="saigon-trail-tilt">
                <Link to={trail.to} className="saigon-trail-card">
                  <img src={trail.photo} alt={trail.title} loading="lazy" className="saigon-trail-photo" />
                  <div className="saigon-trail-shade" />

                  <div className="saigon-trail-top travel-depth-z2">
                    <span className="saigon-trail-icon-orb" aria-hidden="true">
                      <Icon size={19} strokeWidth={2} />
                    </span>
                    <span className="saigon-trail-stamp">{trail.code}</span>
                  </div>

                  <div className="saigon-trail-bottom travel-depth-z1">
                    <h3 className="saigon-trail-title">{trail.title}</h3>
                    <p className="saigon-trail-desc">{trail.desc}</p>
                    <span className="saigon-trail-cta">
                      <span>{trail.cta}</span>
                      <ArrowRight size={14} aria-hidden="true" />
                    </span>
                  </div>
                </Link>
              </TiltCard3D>
            )
          })}
        </div>
      </section>

      {/* 3. Place Discovery: "Một vòng Sài Gòn" (3D Postcard Grid) */}
      <section className="saigon-section" aria-labelledby="around-saigon-heading">
        <div className="saigon-section-head">
          <div>
            <span className="saigon-eyebrow">
              {isVi ? 'Điểm đến tiêu biểu' : 'Featured places'}
            </span>
            <h2 id="around-saigon-heading" className="saigon-section-title">
              {isVi ? 'Một vòng Sài Gòn' : 'Around Saigon'}
            </h2>
          </div>

          <Link to="/places" className="saigon-section-link">
            <span>{isVi ? 'Xem tất cả địa điểm' : 'View all places'}</span>
            <ArrowRight size={16} aria-hidden="true" />
          </Link>
        </div>

        <div className="saigon-places-grid">
          {featuredPlaces.map((place) => {
            const photoUrl = getVerifiedPlacePhoto(place)
            const area = place.district || place.address
            const label = place.category ? categoryLabel(place.category) : ''
            return (
              <TiltCard3D key={place.id} maxTilt={7} scale={1.016} className="saigon-place-tilt-wrap">
                <Link
                  to={`/places/${encodeURIComponent(place.id)}`}
                  className="saigon-place-card"
                >
                  <div className="saigon-place-media">
                    {photoUrl && (
                      <img
                        src={photoUrl}
                        alt={place.name}
                        loading="lazy"
                        className="saigon-place-img"
                        onError={(e) => {
                          e.currentTarget.src = HERO_SECONDARY_IMAGE
                        }}
                      />
                    )}
                    {label && (
                      <span className="saigon-place-stamp-pill travel-depth-z2">
                        {label}
                      </span>
                    )}
                    <span className="saigon-place-open-orb travel-depth-z2" aria-hidden="true">
                      <ArrowUpRight size={15} />
                    </span>
                  </div>

                  <div className="saigon-place-body travel-depth-z1">
                    {label && (
                      <span className="saigon-place-category">
                        {label}
                      </span>
                    )}

                    <h3 className="saigon-place-name">{place.name}</h3>

                    {area && (
                      <div className="saigon-place-area">
                        <MapPin size={14} aria-hidden="true" />
                        <span>{area}</span>
                      </div>
                    )}
                  </div>
                </Link>
              </TiltCard3D>
            )
          })}
        </div>
      </section>

      {/* 4. Full-Width Interactive 3D Map: "Khám phá trên bản đồ" */}
      <section className="saigon-section" aria-labelledby="saigon-map-heading">
        <div className="saigon-section-head">
          <div>
            <span className="saigon-eyebrow">
              {isVi ? 'Bản đồ tương tác 3D' : 'Interactive 3D map'}
            </span>
            <h2 id="saigon-map-heading" className="saigon-section-title">
              {isVi ? 'Khám phá trên bản đồ' : 'Explore on the map'}
            </h2>
            <p className="saigon-section-sub">
              {isVi
                ? 'Quan sát trực quan khối kiến trúc nổi 3D, vị trí các điểm trải nghiệm và xoay góc nhìn khu trung tâm Sài Gòn.'
                : 'Inspect 3D building extrusions, experience markers, and orbit downtown Saigon interactively.'}
            </p>
          </div>

          <div className="saigon-map-actions">
            <Link to="/directions" className="saigon-section-link">
              <Navigation size={15} aria-hidden="true" />
              <span>{isVi ? 'Tìm đường' : 'Directions'}</span>
            </Link>
            <Link to="/map-3d" className="saigon-section-link">
              <span>{isVi ? 'Mở Bản đồ 3D' : 'Open 3D Map'}</span>
              <ArrowRight size={16} aria-hidden="true" />
            </Link>
          </div>
        </div>

        <div className="saigon-map-deck-bar">
          <div className="saigon-map-deck-badges">
            <span className="saigon-map-badge">
              <Layers size={13} aria-hidden="true" />
              <span>{isVi ? 'WebGL 3D · Dinh Độc Lập, Bitexco, Nhà thờ Đức Bà, Bến Thành…' : 'WebGL 3D · Custom Saigon Landmark Models'}</span>
            </span>
            <span className="saigon-map-badge clay">
              <Compass size={13} aria-hidden="true" />
              <span>{isVi ? 'Bấm chọn công trình bên dưới để bay camera 3D' : 'Click any landmark pill below to fly 3D camera'}</span>
            </span>
          </div>
          <span style={{ fontSize: 12.5, color: 'var(--sg-ink-muted)', fontWeight: 600 }}>
            {isVi ? 'Kéo chuột hoặc giữ Ctrl + kéo để xoay góc nhìn 3D' : 'Drag or Ctrl + drag to orbit 3D view'}
          </span>
        </div>

        <div className="saigon-map-frame with-deck">
          <MapGL3DHero />
        </div>
      </section>

      {/* Admin-published collections and guides (renders when content exists) */}
      <HomeContentSections />
    </div>
  )
}
