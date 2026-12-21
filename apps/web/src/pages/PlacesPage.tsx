import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  ArrowRight,
  ArrowUpRight,
  Building2,
  Coffee,
  Compass,
  Drama,
  HeartPulse,
  Landmark,
  Layers,
  MapPin,
  Navigation,
  Palette,
  Search,
  ShieldCheck,
  Sparkles,
  Trees,
  Utensils,
  X,
} from 'lucide-react'
import { getPOIs } from '../api/client'
import { TiltCard3D } from '../components/3d/TiltCard3D'
import { useTranslation } from '../i18n'
import type { POI } from '../types'

const CATEGORY_TABS = [
  { id: 'all', ids: [] as string[] },
  { id: 'tham-quan', ids: ['tham-quan', 'culture', 'heritage', 'local_life'] },
  { id: 'an-uong', ids: ['an-uong', 'food'] },
  { id: 'cafe', ids: ['cafe'] },
  { id: 'giai-tri', ids: ['giai-tri'] },
  { id: 'cho-o', ids: ['cho-o', 'accommodation'] },
  { id: 'handicraft', ids: ['handicraft'] },
  { id: 'nature', ids: ['nature'] },
  { id: 'relaxation', ids: ['relaxation'] },
]

const CATEGORY_ICONS = {
  all: Sparkles,
  'an-uong': Utensils,
  food: Utensils,
  cafe: Coffee,
  'tham-quan': Landmark,
  culture: Landmark,
  heritage: Landmark,
  local_life: Landmark,
  accommodation: Building2,
  'cho-o': Building2,
  'giai-tri': Drama,
  handicraft: Palette,
  nature: Trees,
  relaxation: HeartPulse,
}

const KNOWN_CATEGORY_SLUGS = new Set(Object.keys(CATEGORY_ICONS))

const humanizeDescription = (text: string, label: (slug: string) => string, group: string) =>
  text.replace(/thuộc nhóm ([a-z-]+)/g, (match, slug: string) =>
    KNOWN_CATEGORY_SLUGS.has(slug) ? `${group} ${label(slug).toLowerCase()}` : match
  )

const inTab = (category: string, tabId: string) =>
  tabId === 'all' || (CATEGORY_TABS.find((tab) => tab.id === tabId)?.ids ?? []).includes(category)

function resolvePlacePhoto(place: POI): { url: string | null; credit: string | null; isLocal: boolean } {
  const localDetail = place.details?.images?.find(
    (img) => img.local_url && img.local_url.startsWith('/images/places/')
  )
  if (localDetail?.local_url) {
    const credit = [localDetail.attribution || localDetail.credit_line || localDetail.title, localDetail.license]
      .filter(Boolean)
      .join(' · ')
    return { url: localDetail.local_url, credit: credit || null, isLocal: true }
  }

  const localUrl = place.image_urls?.find((u) => u.startsWith('/images/places/'))
  if (localUrl) {
    return { url: localUrl, credit: place.source_attribution || null, isLocal: true }
  }

  const licensedDetail = place.details?.images?.find((img) => (img.local_url || img.url) && img.source_url)
  if (licensedDetail) {
    const credit = [licensedDetail.attribution || licensedDetail.credit_line || licensedDetail.title, licensedDetail.license]
      .filter(Boolean)
      .join(' · ')
    return { url: licensedDetail.local_url || licensedDetail.url || null, credit: credit || null, isLocal: false }
  }

  const firstUrl = place.image_urls?.[0] ?? null
  return { url: firstUrl, credit: place.source_attribution || null, isLocal: Boolean(firstUrl?.startsWith('/images/')) }
}

function normalizeDistrictLabel(raw?: string | null): string {
  if (!raw) return ''
  const first = raw.split(',')[0].trim()
  if (/^(quận\s*1|district\s*1|q\.?\s*1)$/i.test(first)) return 'Quận 1'
  if (/^(quận\s*3|district\s*3|q\.?\s*3)$/i.test(first)) return 'Quận 3'
  if (/^(quận\s*4|district\s*4|q\.?\s*4)$/i.test(first)) return 'Quận 4'
  if (/^(quận\s*5|district\s*5|q\.?\s*5)$/i.test(first)) return 'Quận 5'
  if (/^(quận\s*10|district\s*10|q\.?\s*10)$/i.test(first)) return 'Quận 10'
  return first
}

const PAGE_BATCH_SIZE = 24

export function PlacesPage() {
  const { t, locale } = useTranslation()
  const navigate = useNavigate()
  const isVi = locale === 'vi'

  const catLabel = (slug: string) => {
    const mapped = ({ heritage: 'culture', local_life: 'tham-quan', accommodation: 'cho-o' } as Record<string, string>)[slug] ?? slug
    const key = `places.meta.${mapped}`
    const translated = t(key)
    return translated === key ? slug : translated
  }

  const [places, setPlaces] = useState<POI[]>([])
  const [query, setQuery] = useState('')
  const [selectedCategory, setSelectedCategory] = useState('all')
  const [selectedDistrict, setSelectedDistrict] = useState('all')
  const [sortBy, setSortBy] = useState<'featured' | 'az'>('featured')
  const [visibleCount, setVisibleCount] = useState(PAGE_BATCH_SIZE)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    getPOIs('citywide')
      .then(setPlaces)
      .catch(() => setError(t('places.loadError')))
      .finally(() => setLoading(false))
  }, [t])

  // Reset pagination batch when filters change
  useEffect(() => {
    setVisibleCount(PAGE_BATCH_SIZE)
  }, [query, selectedCategory, selectedDistrict, sortBy])

  const topDistricts = useMemo(() => {
    const counts = new Map<string, number>()
    for (const p of places) {
      const label = normalizeDistrictLabel(p.district)
      if (!label) continue
      counts.set(label, (counts.get(label) ?? 0) + 1)
    }
    return [...counts.entries()]
      .sort((a, b) => b[1] - a[1])
      .slice(0, 7)
      .map(([name, count]) => ({ name, count }))
  }, [places])

  const filteredPlaces = useMemo(() => {
    let list = places
    if (selectedCategory !== 'all') {
      list = list.filter((p) => inTab(p.category, selectedCategory))
    }
    if (selectedDistrict !== 'all') {
      list = list.filter((p) => normalizeDistrictLabel(p.district) === selectedDistrict)
    }
    const val = query.trim().toLocaleLowerCase('vi')
    if (val) {
      list = list.filter((p) =>
        `${p.name} ${p.address || ''} ${p.district || ''} ${p.description || ''}`
          .toLocaleLowerCase('vi')
          .includes(val)
      )
    }

    const sorted = [...list]
    if (sortBy === 'featured') {
      sorted.sort((a, b) => {
        const pa = resolvePlacePhoto(a)
        const pb = resolvePlacePhoto(b)
        const scoreA = (a.is_landmark ? 4 : 0) + (pa.isLocal ? 3 : pa.url ? 2 : 0) + (a.verification_status === 'verified' ? 1 : 0)
        const scoreB = (b.is_landmark ? 4 : 0) + (pb.isLocal ? 3 : pb.url ? 2 : 0) + (b.verification_status === 'verified' ? 1 : 0)
        if (scoreB !== scoreA) return scoreB - scoreA
        return a.name.localeCompare(b.name, 'vi')
      })
    } else {
      sorted.sort((a, b) => a.name.localeCompare(b.name, 'vi'))
    }
    return sorted
  }, [places, selectedCategory, selectedDistrict, query, sortBy])

  const displayedPlaces = useMemo(
    () => filteredPlaces.slice(0, visibleCount),
    [filteredPlaces, visibleCount]
  )

  const hasActiveFilter = query.trim() !== '' || selectedCategory !== 'all' || selectedDistrict !== 'all'

  return (
    <div className="page-wrap places-editorial-page">
      {/* 1. Editorial Destination Atlas Hero */}
      <header className="places-editorial-hero">
        <div className="places-editorial-hero-top">
          <div style={{ maxWidth: 690 }}>
            <div className="flex items-center gap-2.5 flex-wrap mb-2">
              <span className="saigon-eyebrow" style={{ marginBottom: 0 }}>
                <Compass size={13} style={{ display: 'inline', marginRight: 6 }} aria-hidden="true" />
                {isVi ? 'Cẩm nang Điểm đến Sài Gòn' : 'Saigon Destination Guide'}
              </span>
              <span className="travel-pilot-pill">
                <ShieldCheck size={12} aria-hidden="true" />
                <span>
                  {isVi
                    ? `${places.length || '1.000+'} địa điểm đã xác thực`
                    : `${places.length || '1,000+'} verified places`}
                </span>
              </span>
            </div>

            <h1 className="page-heading-3d">
              {isVi ? 'Khám phá những góc phố & địa danh đặc sắc' : 'Discover Saigon’s Landmarks & Hidden Gems'}
            </h1>
            <p className="page-subtext-3d" style={{ marginTop: 8, color: 'var(--sg-ink-secondary)' }}>
              {isVi
                ? 'Từ các công trình kiến trúc trăm năm, bảo tàng nghệ thuật đến quán cà phê trong hẻm và điểm hẹn ven sông Sài Gòn.'
                : 'From century-old Indochine landmarks and art museums to tucked-away alley cafés and riverfront promenades.'}
            </p>
          </div>

          <div className="places-editorial-quick-actions">
            <Link to="/map-3d" className="saigon-section-link">
              <Layers size={15} aria-hidden="true" />
              <span>{isVi ? 'Xem Bản đồ 3D' : '3D City Map'}</span>
            </Link>
            <Link to="/directions" className="saigon-section-link">
              <Navigation size={15} aria-hidden="true" />
              <span>{isVi ? 'Tìm đường' : 'Directions'}</span>
            </Link>
          </div>
        </div>

        {/* Integrated Search & Sort Row */}
        <div className="places-editorial-search-row">
          <label className="places-editorial-search">
            <Search size={18} aria-hidden="true" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={
                isVi
                  ? 'Tìm tên địa điểm, con đường, bảo tàng, quán cà phê…'
                  : 'Search place name, street, museum, café…'
              }
            />
            {query && (
              <button
                type="button"
                onClick={() => setQuery('')}
                className="places-editorial-clear"
                aria-label={t('places.searchClear')}
              >
                <X size={15} />
              </button>
            )}
          </label>

          <div className="places-editorial-sort">
            <button
              type="button"
              className={`places-sort-pill ${sortBy === 'featured' ? 'active' : ''}`}
              onClick={() => setSortBy('featured')}
            >
              {isVi ? 'Tiêu biểu & Có ảnh' : 'Featured & Photos'}
            </button>
            <button
              type="button"
              className={`places-sort-pill ${sortBy === 'az' ? 'active' : ''}`}
              onClick={() => setSortBy('az')}
            >
              {isVi ? 'Tên A → Z' : 'Name A → Z'}
            </button>
          </div>
        </div>
      </header>

      {/* 2. Category & District Filter Strips */}
      <section className="places-editorial-filters" aria-label={isVi ? 'Bộ lọc địa điểm' : 'Place filters'}>
        <div className="places-cat-strip">
          {CATEGORY_TABS.map((cat) => {
            const active = selectedCategory === cat.id
            const count = places.filter((p) => inTab(p.category, cat.id)).length
            if (cat.id !== 'all' && count === 0 && !active) return null
            const CategoryIcon = CATEGORY_ICONS[cat.id as keyof typeof CATEGORY_ICONS] ?? Sparkles

            return (
              <button
                key={cat.id}
                type="button"
                onClick={() => setSelectedCategory(cat.id)}
                className={`places-editorial-cat-pill ${active ? 'active' : ''}`}
              >
                <CategoryIcon size={15} strokeWidth={1.9} aria-hidden="true" />
                <span>{t(`places.cat.${cat.id}`)}</span>
                <span className="places-editorial-count">{count}</span>
              </button>
            )
          })}
        </div>

        {topDistricts.length > 1 && (
          <div className="places-district-strip">
            <span className="places-district-label">
              <MapPin size={13} aria-hidden="true" />
              <span>{isVi ? 'Khu vực:' : 'Area:'}</span>
            </span>
            <button
              type="button"
              className={`places-district-chip ${selectedDistrict === 'all' ? 'active' : ''}`}
              onClick={() => setSelectedDistrict('all')}
            >
              {isVi ? 'Tất cả' : 'All areas'}
            </button>
            {topDistricts.map((d) => (
              <button
                key={d.name}
                type="button"
                className={`places-district-chip ${selectedDistrict === d.name ? 'active' : ''}`}
                onClick={() => setSelectedDistrict(selectedDistrict === d.name ? 'all' : d.name)}
              >
                {d.name}
              </button>
            ))}
          </div>
        )}
      </section>

      {error && <div className="inline-alert-3d mb-6">{error}</div>}

      {/* Results Summary Bar */}
      <div className="places-editorial-meta">
        <span>
          {isVi
            ? `Đang hiển thị ${displayedPlaces.length} / ${filteredPlaces.length} địa điểm`
            : `Showing ${displayedPlaces.length} of ${filteredPlaces.length} places`}
          {selectedCategory !== 'all' ? ` · ${t(`places.cat.${selectedCategory}`)}` : ''}
          {selectedDistrict !== 'all' ? ` · ${selectedDistrict}` : ''}
        </span>
        {hasActiveFilter && (
          <button
            type="button"
            className="places-reset-link"
            onClick={() => {
              setQuery('')
              setSelectedCategory('all')
              setSelectedDistrict('all')
            }}
          >
            {isVi ? 'Xóa bộ lọc' : 'Clear filters'}
          </button>
        )}
      </div>

      {/* 3. 3D Postcard Destination Grid */}
      {loading ? (
        <div className="places-loading-box">
          <div className="places-spinner" />
          <p>{t('places.loading')}</p>
        </div>
      ) : displayedPlaces.length > 0 ? (
        <>
          <div className="places-editorial-grid">
            {displayedPlaces.map((place) => {
              const photo = resolvePlacePhoto(place)
              const label = KNOWN_CATEGORY_SLUGS.has(place.category) ? catLabel(place.category) : place.category
              const CategoryIcon = CATEGORY_ICONS[place.category as keyof typeof CATEGORY_ICONS] ?? MapPin
              const areaText = place.district || place.address || t('places.defaultDistrict')

              return (
                <TiltCard3D key={place.id} maxTilt={6} scale={1.015} className="saigon-place-tilt-wrap">
                  <article className="places-editorial-card">
                    <Link
                      to={`/places/${encodeURIComponent(place.id)}`}
                      className="places-editorial-media"
                      aria-label={place.name}
                    >
                      {photo.url ? (
                        <img
                          src={photo.url}
                          alt={place.name}
                          loading="lazy"
                          className="places-editorial-img"
                          onError={(e) => {
                            const img = e.currentTarget
                            img.style.display = 'none'
                            const fallback = img.parentElement?.querySelector('.places-editorial-illust') as HTMLElement | null
                            if (fallback) fallback.style.display = 'flex'
                          }}
                        />
                      ) : null}

                      <div
                        className="places-editorial-illust"
                        style={{ display: photo.url ? 'none' : 'flex' }}
                      >
                        <div className="places-editorial-illust-orb">
                          <CategoryIcon size={28} strokeWidth={1.7} aria-hidden="true" />
                        </div>
                        <span>{label}</span>
                      </div>

                      <span className="saigon-place-stamp-pill travel-depth-z2">
                        <CategoryIcon size={13} strokeWidth={2} aria-hidden="true" />
                        <span>{label}</span>
                      </span>

                      <span className="saigon-place-open-orb travel-depth-z2" aria-hidden="true">
                        <ArrowUpRight size={15} />
                      </span>
                    </Link>

                    <div className="places-editorial-body travel-depth-z1">
                      <div className="places-editorial-badges">
                        <span className="places-area-tag">
                          <MapPin size={12} aria-hidden="true" />
                          <span>{areaText}</span>
                        </span>
                        {place.verification_status === 'verified' && (
                          <span className="places-verified-tag">
                            <ShieldCheck size={12} aria-hidden="true" />
                            <span>{t('places.verified')}</span>
                          </span>
                        )}
                      </div>

                      <h3 className="places-editorial-title">
                        <Link to={`/places/${encodeURIComponent(place.id)}`}>{place.name}</Link>
                      </h3>

                      {place.address && place.address !== place.district && (
                        <p className="places-editorial-addr">{place.address}</p>
                      )}

                      {place.description && (
                        <p className="places-editorial-desc">
                          {humanizeDescription(place.description, catLabel, t('places.group'))}
                        </p>
                      )}

                      <div className="places-editorial-footer">
                        <Link to={`/places/${encodeURIComponent(place.id)}`} className="places-detail-btn">
                          <span>{t('places.viewDetail')}</span>
                          <ArrowRight size={14} aria-hidden="true" />
                        </Link>
                        <button
                          type="button"
                          className="places-route-icon-btn"
                          onClick={() => navigate(`/directions?dest=${encodeURIComponent(place.id)}`)}
                          title={isVi ? `Chỉ đường tới ${place.name}` : `Directions to ${place.name}`}
                          aria-label={isVi ? `Chỉ đường tới ${place.name}` : `Directions to ${place.name}`}
                        >
                          <Navigation size={14} aria-hidden="true" />
                        </button>
                      </div>
                    </div>
                  </article>
                </TiltCard3D>
              )
            })}
          </div>

          {visibleCount < filteredPlaces.length && (
            <div className="places-load-more-wrap">
              <button
                type="button"
                className="saigon-section-link"
                onClick={() => setVisibleCount((prev) => prev + PAGE_BATCH_SIZE)}
              >
                <span>
                  {isVi
                    ? `Xem thêm địa điểm (${filteredPlaces.length - visibleCount} còn lại)`
                    : `Load more places (${filteredPlaces.length - visibleCount} remaining)`}
                </span>
                <ArrowRight size={15} aria-hidden="true" />
              </button>
            </div>
          )}
        </>
      ) : (
        <div className="places-empty-box">
          <div className="empty-icon-wrap">
            <Search size={32} />
          </div>
          <h3>{t('places.emptyTitle')}</h3>
          <p>{t('places.emptyHint')}</p>
          <button
            type="button"
            onClick={() => {
              setQuery('')
              setSelectedCategory('all')
              setSelectedDistrict('all')
            }}
            className="btn-reset-search"
          >
            {t('places.viewAll', { count: places.length })}
          </button>
        </div>
      )}
    </div>
  )
}
