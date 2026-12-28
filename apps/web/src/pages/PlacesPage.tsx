import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Box, FileSpreadsheet, Navigation, PlusCircle, Search, X } from 'lucide-react'
import { getPOIs } from '../api/client'
import { useAuth } from '../auth'
import { areaLabel, categoryHue, categoryIcon, isKnownCategory } from '../categories'
import { resolveInteriorSceneForPOI } from '../components/3d/interiorRegistry'
import { ContributePOIModal } from '../components/map/ContributePOIModal'
import { useTranslation } from '../i18n'
import { filterGroups, labelName, matchesLabels, readLabels, writeLabels } from '../insightLabels'
import { trustText } from '../components/trip/stopFacts'
import type { POI } from '../types'

const CATEGORY_TABS = [
  { id: 'all', ids: [] as string[] },
  { id: 'tham-quan', ids: ['tham-quan', 'culture', 'heritage', 'local_life'] },
  { id: 'an-uong', ids: ['an-uong', 'food'] },
  { id: 'cafe', ids: ['cafe'] },
  { id: 'giai-tri', ids: ['giai-tri'] },
  { id: 'shopping', ids: ['shopping'] },
  { id: 'cho-o', ids: ['cho-o', 'accommodation'] },
  { id: 'handicraft', ids: ['handicraft'] },
  { id: 'nature', ids: ['nature'] },
  { id: 'relaxation', ids: ['relaxation'] },
]

const humanizeDescription = (text: string, label: (slug: string) => string, group: string) =>
  text.replace(/thuộc nhóm ([a-z-]+)/g, (match, slug: string) =>
    isKnownCategory(slug) ? `${group} ${label(slug).toLowerCase()}` : match
  )

const inTab = (category: string, tabId: string) =>
  tabId === 'all' || (CATEGORY_TABS.find((tab) => tab.id === tabId)?.ids ?? []).includes(category)

// This record's only local photo is a list of massacre victims, which must not serve as a cover.
const NOT_A_COVER = '/images/places/hcmc/sai-gon-bao-tang-chung-tich-chien-tranh.jpg'

function resolvePlacePhoto(place: POI): { url: string | null; credit: string | null; isLocal: boolean } {
  if (place.image_urls?.includes(NOT_A_COVER)) return { url: null, credit: null, isLocal: false }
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

/** The two catalogue imports overlap: same name within ~200 m is the same place, so keep the first (richer) record. */
export function uniquePlaces(places: POI[]): POI[] {
  const kept = new Map<string, POI[]>()
  return places.filter((place) => {
    const key = place.name.trim().toLocaleLowerCase('vi')
    const same = kept.get(key) ?? []
    if (same.some((other) => Math.hypot(other.latitude - place.latitude, other.longitude - place.longitude) < 0.002)) return false
    kept.set(key, [...same, place])
    return true
  })
}

const PAGE_BATCH_SIZE = 24

export function PlacesPage() {
  const { user } = useAuth()
  const { t, locale } = useTranslation()
  const isVi = locale === 'vi'
  const [contribOpen, setContribOpen] = useState(false)

  const catLabel = (slug: string) => {
    const mapped = ({ heritage: 'culture', local_life: 'tham-quan', accommodation: 'cho-o' } as Record<string, string>)[slug] ?? slug
    const key = `places.meta.${mapped}`
    const translated = t(key)
    return translated === key ? slug : translated
  }

  const [places, setPlaces] = useState<POI[]>([])
  const [searchParams, setSearchParams] = useSearchParams()
  const selectedLabels = readLabels(searchParams)
  const labelKey = selectedLabels.join()
  const setLabels = (codes: string[]) =>
    setSearchParams((params) => writeLabels(params, codes), { replace: true })
  const [query, setQuery] = useState(() => searchParams.get('q') ?? '')
  const [selectedCategory, setSelectedCategory] = useState(() => CATEGORY_TABS.find((tab) => tab.id === searchParams.get('category'))?.id ?? 'all')
  const [selectedDistrict, setSelectedDistrict] = useState('all')
  const [interiorOnly, setInteriorOnly] = useState(false)
  const [sortBy, setSortBy] = useState<'featured' | 'az'>('featured')
  const [visibleCount, setVisibleCount] = useState(PAGE_BATCH_SIZE)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    getPOIs('citywide')
      .then((items) => setPlaces(uniquePlaces(items)))
      .catch(() => setError(t('places.loadError')))
      .finally(() => setLoading(false))
  }, [t])

  // Reset pagination batch when filters change
  useEffect(() => {
    setVisibleCount(PAGE_BATCH_SIZE)
  }, [query, selectedCategory, selectedDistrict, interiorOnly, sortBy, labelKey])

  // Offer a label only if a loaded place has it as told; a ticked one stays, so it can be unticked.
  const labelGroups = filterGroups
    .map((group) => ({
      ...group,
      labels: group.labels.filter(
        (label) => selectedLabels.includes(label.id) || places.some((p) => matchesLabels(p.insight, [label.id]))
      ),
    }))
    .filter((group) => group.labels.length > 0)

  const topDistricts = useMemo(() => {
    const counts = new Map<string, number>()
    for (const p of places) {
      const label = areaLabel(p.district)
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
      list = list.filter((p) => areaLabel(p.district) === selectedDistrict)
    }
    if (interiorOnly) {
      list = list.filter((p) => Boolean(resolveInteriorSceneForPOI(p)))
    }
    if (labelKey) {
      list = list.filter((p) => matchesLabels(p.insight, labelKey.split(',')))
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
        const scoreA = (resolveInteriorSceneForPOI(a) ? 8 : 0) + (a.is_landmark ? 4 : 0) + (pa.isLocal ? 3 : pa.url ? 2 : 0) + (a.verification_status === 'verified' ? 1 : 0)
        const scoreB = (resolveInteriorSceneForPOI(b) ? 8 : 0) + (b.is_landmark ? 4 : 0) + (pb.isLocal ? 3 : pb.url ? 2 : 0) + (b.verification_status === 'verified' ? 1 : 0)
        if (scoreB !== scoreA) return scoreB - scoreA
        return a.name.localeCompare(b.name, 'vi')
      })
    } else {
      sorted.sort((a, b) => a.name.localeCompare(b.name, 'vi'))
    }
    return sorted
  }, [places, selectedCategory, selectedDistrict, interiorOnly, query, sortBy, labelKey])

  const displayedPlaces = useMemo(
    () => filteredPlaces.slice(0, visibleCount),
    [filteredPlaces, visibleCount]
  )

  const hasActiveFilter = query.trim() !== '' || selectedCategory !== 'all' || selectedDistrict !== 'all' || interiorOnly || labelKey !== ''

  const clearFilters = () => {
    setQuery('')
    setSelectedCategory('all')
    setSelectedDistrict('all')
    setInteriorOnly(false)
    setSearchParams((params) => {
      const next = writeLabels(params, [])
      next.delete('q')
      next.delete('category')
      return next
    }, { replace: true })
  }

  return (
    <div className="page-wrap places-editorial-page">
      <header className="page-head">
        <h1>{isVi ? 'Địa điểm ở Sài Gòn' : 'Places in Saigon'}</h1>
        <p>
          {isVi
            ? 'Công trình, bảo tàng, quán ăn, cà phê và chỗ nghỉ. Giờ mở cửa và giá cần kiểm tra theo nguồn ghi ở từng trang.'
            : 'Buildings, museums, food, coffee and stays. Check hours and prices against the source on each page.'}
        </p>
        <div className="action-row">
          <button type="button" className="btn-solid" onClick={() => setContribOpen(true)}>
            <PlusCircle size={15} className="inline mr-1" aria-hidden="true" />
            {isVi ? 'Đóng góp địa điểm mới' : 'Contribute a place'}
          </button>
          {user?.role === 'admin' && (
            <Link to="/admin/contributions" className="btn-line">
              <FileSpreadsheet size={15} className="inline mr-1" aria-hidden="true" />
              {isVi ? 'Duyệt & Xuất Sheet POI' : 'Verify & Export POI Sheet'}
            </Link>
          )}
          <Link to="/map" className="btn-line">{isVi ? 'Mở bản đồ 2D / 3D' : 'Open 2D / 3D map'}</Link>
          <Link to="/map?tab=directions" className="btn-line">{isVi ? 'Tìm đường' : 'Directions'}</Link>
        </div>
      </header>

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
              className={`places-sort-pill ${interiorOnly ? 'active' : ''}`}
              onClick={() => setInteriorOnly((prev) => !prev)}
            >
              <Box size={14} className="inline mr-1" aria-hidden="true" />
              {isVi ? 'Có 3D bên trong' : '3D Interior'}
            </button>
            <button
              type="button"
              className={`places-sort-pill ${sortBy === 'featured' ? 'active' : ''}`}
              onClick={() => setSortBy('featured')}
            >
              {isVi ? 'Nổi bật' : 'Featured'}
            </button>
            <button
              type="button"
              className={`places-sort-pill ${sortBy === 'az' ? 'active' : ''}`}
              onClick={() => setSortBy('az')}
            >
              {isVi ? 'Tên A-Z' : 'Name A-Z'}
            </button>
          </div>
        </div>

      <section className="places-editorial-filters" aria-label={isVi ? 'Bộ lọc địa điểm' : 'Place filters'}>
        <div className="places-cat-strip">
          {CATEGORY_TABS.map((cat) => {
            const active = selectedCategory === cat.id
            const count = places.filter((p) => inTab(p.category, cat.id)).length
            if (cat.id !== 'all' && count === 0 && !active) return null
            const CategoryIcon = categoryIcon(cat.id)

            return (
              <button
                key={cat.id}
                type="button"
                onClick={() => setSelectedCategory(cat.id)}
                data-hue={cat.id === 'all' ? undefined : categoryHue(cat.id)}
                aria-pressed={active}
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
            <span className="places-district-label">{isVi ? 'Khu vực' : 'Area'}</span>
            <button
              type="button"
              className={`places-district-chip ${selectedDistrict === 'all' ? 'active' : ''}`}
              aria-pressed={selectedDistrict === 'all'}
              onClick={() => setSelectedDistrict('all')}
            >
              {isVi ? 'Tất cả' : 'All areas'}
            </button>
            {topDistricts.map((d) => (
              <button
                key={d.name}
                type="button"
                className={`places-district-chip ${selectedDistrict === d.name ? 'active' : ''}`}
                aria-pressed={selectedDistrict === d.name}
                onClick={() => setSelectedDistrict(selectedDistrict === d.name ? 'all' : d.name)}
              >
                {d.name}
              </button>
            ))}
          </div>
        )}

        {labelGroups.map((group) => (
          <div key={group.id} className="places-district-strip" role="group" aria-label={group[locale]}>
            <span className="places-district-label" aria-hidden="true">{group[locale]}</span>
            {group.labels.map((label) => {
              const active = selectedLabels.includes(label.id)
              return (
                <button
                  key={label.id}
                  type="button"
                  className={`places-district-chip ${active ? 'active' : ''}`}
                  aria-pressed={active}
                  onClick={() => setLabels(active ? selectedLabels.filter((code) => code !== label.id) : [...selectedLabels, label.id])}
                >
                  {label[locale]}
                </button>
              )
            })}
          </div>
        ))}
      </section>

      {error && <div className="inline-alert-3d mb-6">{error}</div>}

      {/* Results Summary Bar */}
      <div className="places-editorial-meta">
        <span>
          {isVi
            ? `Đang hiển thị ${displayedPlaces.length} trong ${filteredPlaces.length} địa điểm`
            : `Showing ${displayedPlaces.length} of ${filteredPlaces.length} places`}
          {selectedCategory !== 'all' ? `, ${t(`places.cat.${selectedCategory}`)}` : ''}
          {selectedDistrict !== 'all' ? `, ${selectedDistrict}` : ''}
          {selectedLabels.map((code) => `, ${labelName(code, locale)}`).join('')}
        </span>
        {hasActiveFilter && (
          <button
            type="button"
            className="places-reset-link"
            onClick={clearFilters}
          >
            {isVi ? 'Xóa bộ lọc' : 'Clear filters'}
          </button>
        )}
      </div>

      {loading ? (
        <div className="places-editorial-grid" role="status" aria-label={t('places.loading')}>
          {Array.from({ length: 6 }, (_, i) => <div key={i} className="nx-skeleton place-skeleton" />)}
        </div>
      ) : displayedPlaces.length > 0 ? (
        <>
          <div className="places-editorial-grid">
            {displayedPlaces.map((place) => {
              const photo = resolvePlacePhoto(place)
              const label = isKnownCategory(place.category) ? catLabel(place.category) : place.category
              const CategoryIcon = categoryIcon(place.category)
              const href = `/places/${encodeURIComponent(place.id)}`
              const areaText = areaLabel(place.district) || place.address || t('places.defaultDistrict')

              return (
                <article key={place.id} className="place-card" data-hue={categoryHue(place.category)}>
                  <Link to={href} viewTransition tabIndex={-1} aria-hidden="true" className="place-photo">
                    <CategoryIcon size={40} strokeWidth={1.4} />
                    {photo.url && <img src={photo.url} alt="" loading="lazy" onError={(e) => { e.currentTarget.hidden = true }} />}
                  </Link>
                  <h3><Link to={href} viewTransition className="plate">{place.name}</Link></h3>
                  <p className="place-addr">{place.address || areaText}</p>
                  {place.description && <p className="place-desc">{humanizeDescription(place.description, catLabel, t('places.group'))}</p>}
                  <p className="place-meta">
                    <span><CategoryIcon size={16} aria-hidden="true" /> {label}</span>
                    <span>{trustText({ trust: place.trust, people_count: place.insight?.people_count }, locale)}</span>
                    <span className="inline-flex items-center gap-3">
                      {resolveInteriorSceneForPOI(place) && (
                        <Link
                          to={`${href}?interior=1`}
                          aria-label={isVi ? `Xem 3D bên trong ${place.name}` : `Explore 3D interior of ${place.name}`}
                        >
                          <Box size={15} aria-hidden="true" /> {isVi ? 'Xem 3D bên trong' : '3D inside'}
                        </Link>
                      )}
                      <Link
                        to={`/map?tab=directions&dest=${encodeURIComponent(place.id)}`}
                        aria-label={isVi ? `Chỉ đường tới ${place.name}` : `Directions to ${place.name}`}
                      >
                        <Navigation size={16} aria-hidden="true" /> {isVi ? 'Chỉ đường' : 'Directions'}
                      </Link>
                    </span>
                  </p>
                </article>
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
                {isVi
                  ? `Xem thêm (còn ${filteredPlaces.length - visibleCount})`
                  : `Load more (${filteredPlaces.length - visibleCount} left)`}
              </button>
            </div>
          )}
        </>
      ) : (
        <div className="places-empty-box">
          <h3>{t('places.emptyTitle')}</h3>
          <p>{t('places.emptyHint')}</p>
          <button
            type="button"
            onClick={clearFilters}
            className="btn-line"
          >
            {t('places.viewAll', { count: places.length })}
          </button>
        </div>
      )}

      <ContributePOIModal open={contribOpen} onClose={() => setContribOpen(false)} />
    </div>
  )
}
