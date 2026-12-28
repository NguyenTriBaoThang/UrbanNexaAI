import { useEffect, useMemo, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, ChevronsDown, Eye, EyeOff, Layers, MousePointerClick, Search, Sparkles } from 'lucide-react'
import { useLocation } from 'react-router-dom'
import { api } from '../api/client'
import {
  CUISINE_CATEGORIES,
  VIETNAMESE_DISHES,
  type CuisineCategory,
  type VietnameseDish,
} from '../data/vietnameseCuisine'
import { ExplodedDishArtwork } from '../components/cuisine/ExplodedDishArtwork'
import { DishNotes, DishPoiDrawer, matchPoisForDish, type PublicPoiSummary } from '../components/cuisine/DishPoiDrawer'
import { DISH_PHYSICAL_CONFIGS } from '../components/cuisine/physicalAssembly'
import { useScrollPin } from '../components/cuisine/useScrollPin'
import { useTranslation } from '../i18n'
import './cuisine.css'

const DISH_HUE: Record<string, string> = {
  'pho-bo': 'orange',
  'com-tam': 'teal',
  'banh-mi': 'gold',
  'ca-phe-sua-da': 'plum',
  'oc-sai-gon': 'orange',
  'hu-tieu': 'teal',
  'banh-xeo': 'gold',
  'lau-nam-bo': 'orange',
  'bun-bo-hue': 'pink',
  'che-sai-gon': 'plum',
}

const HERO_DISHES = VIETNAMESE_DISHES.filter((dish) => dish.hero)
const RAIL_DISHES = VIETNAMESE_DISHES.filter((dish) => !dish.hero)

interface DishStageProps {
  dish: VietnameseDish
  index: number
  poiCount: number
  scrollMode: boolean
  onOpen: () => void
}

function DishStage({ dish, index, poiCount, scrollMode, onOpen }: DishStageProps) {
  const { locale } = useTranslation()
  const vi = locale === 'vi'
  const runwayRef = useRef<HTMLElement>(null)

  // Manual click & precision scrub state (also lets user drag 0..100% smoothly on any dish!)
  const [manualProgress, setManualProgress] = useState<number | null>(null)
  const [manualActiveId, setManualActiveId] = useState<string | null>(dish.layers[0]?.id ?? null)
  const [showPins, setShowPins] = useState(true)
  const [purePngMode, setPurePngMode] = useState(false)

  const {
    progress,
    explodeFactor,
    activeAct,
    reducedMotion,
    isCompactViewport,
    jumpToProgress,
  } = useScrollPin(runwayRef, dish.layers.length, scrollMode)

  const useScrollDriver = scrollMode && !reducedMotion && !isCompactViewport && manualProgress === null

  const hasPhysicalAssembly = Boolean(DISH_PHYSICAL_CONFIGS[dish.id])
  const effectiveExplode = manualProgress !== null ? manualProgress : useScrollDriver ? explodeFactor : 0
  const isExpanded = effectiveExplode >= 0.2 || (hasPhysicalAssembly && purePngMode)

  const activeLayerIndex =
    hasPhysicalAssembly && purePngMode
      ? Math.max(0, dish.layers.findIndex((l) => l.id === manualActiveId))
      : manualProgress !== null
        ? effectiveExplode >= 0.14
          ? Math.max(0, dish.layers.findIndex((l) => l.id === manualActiveId))
          : -1
        : useScrollDriver
          ? activeAct
          : -1

  const activeLayer = activeLayerIndex >= 0 ? dish.layers[activeLayerIndex] : null

  // When scrolling resumes after manual scrubbing in scroll mode, let user click "Theo cuộn" or continue manually
  useEffect(() => {
    if (!scrollMode) return
    setManualProgress(null)
  }, [scrollMode])

  const handleToggleExpand = () => {
    if (useScrollDriver) {
      jumpToProgress(isExpanded ? 0.0 : 0.34)
    } else {
      setManualProgress((prev) => ((prev ?? 0) >= 0.45 ? 0 : 1))
    }
  }

  const handleSelectLayer = (layerId: string) => {
    const idx = dish.layers.findIndex((l) => l.id === layerId)
    if (idx < 0) return
    setManualActiveId(layerId)
    if (hasPhysicalAssembly && purePngMode) {
      return
    }
    if (useScrollDriver) {
      const targetP = 0.24 + ((idx + 0.5) / dish.layers.length) * 0.76
      jumpToProgress(targetP)
    } else {
      setManualProgress((prev) => (prev !== null && prev >= 0.14 ? prev : 1))
    }
  }

  const handleScrubSlider = (value: number) => {
    setManualProgress(value)
    if (value >= 0.14 && !manualActiveId && dish.layers[0]) {
      setManualActiveId(dish.layers[0].id)
    }
  }

  return (
    <section
      id={dish.id}
      ref={runwayRef}
      className={`dish-runway ${useScrollDriver ? 'is-pinned-runway' : 'is-compact-runway'}`}
      data-hue={DISH_HUE[dish.id]}
    >
      <div className={useScrollDriver ? 'dish-sticky-frame' : 'dish-static-frame'}>
        {/* Top Story Progress Bar & Act Pills */}
        <div className="dish-story-bar">
          <div className="dish-story-meta">
            <span className="dish-index-chip">
              {String(index + 1).padStart(2, '0')} / {String(HERO_DISHES.length).padStart(2, '0')}
            </span>
            <span className="dish-story-status">
              {activeLayerIndex < 0
                ? vi
                  ? 'Nguyên bản · Cuộn xuống để tách lớp'
                  : 'Whole dish · Scroll down to separate'
                : vi
                  ? `Hồi ${activeLayerIndex + 1}/${dish.layers.length}: ${activeLayer?.label}`
                  : `Act ${activeLayerIndex + 1}/${dish.layers.length}: ${activeLayer?.englishLabel}`}
            </span>
          </div>

          <div className="dish-act-pills" role="tablist" aria-label={vi ? 'Các lớp nguyên liệu' : 'Ingredient layers'}>
            <button
              type="button"
              role="tab"
              aria-selected={activeLayerIndex < 0}
              className={`dish-act-pill ${activeLayerIndex < 0 ? 'is-active' : ''}`}
              onClick={() => (useScrollDriver ? jumpToProgress(0.0) : setManualProgress(0))}
            >
              {vi ? 'Tổng thể' : 'Whole'}
            </button>
            {dish.layers.map((layer, idx) => (
              <button
                key={layer.id}
                type="button"
                role="tab"
                aria-selected={activeLayerIndex === idx}
                className={`dish-act-pill ${activeLayerIndex === idx ? 'is-active' : ''}`}
                onClick={() => handleSelectLayer(layer.id)}
              >
                0{idx + 1}
              </button>
            ))}
          </div>

          {useScrollDriver && (
            <div className="dish-progress-track" aria-hidden="true">
              <span style={{ transform: `scaleX(${progress.toFixed(3)})` }} />
            </div>
          )}
        </div>

        {/* Main 2-Column Pinned Stage */}
        <div className="dish">
          <div className="dish-stage-col">
            <div className="dish-stage">
              <ExplodedDishArtwork
                dishId={dish.id}
                dishName={vi ? dish.name : dish.englishName}
                assembledImage={dish.assembledImage}
                layers={dish.layers}
                explodeProgress={effectiveExplode}
                activeLayerId={activeLayer?.id ?? null}
                locale={vi ? 'vi' : 'en'}
                showLeaderLines={showPins}
                purePngOnly={hasPhysicalAssembly && purePngMode}
                onToggleExpand={handleToggleExpand}
                onSelectLayer={handleSelectLayer}
              />

              {/* Floating Scroll / Tap Cue when still assembled */}
              {effectiveExplode < 0.14 && !(hasPhysicalAssembly && purePngMode) && (
                <button
                  type="button"
                  className="dish-scroll-cue"
                  onClick={handleToggleExpand}
                >
                  <ChevronsDown size={15} aria-hidden="true" />
                  <span>
                    {hasPhysicalAssembly
                      ? vi
                        ? `Bấm trực tiếp vào món hoặc kéo thanh dưới để tách ${dish.layers.length} nguyên liệu`
                        : `Click dish or drag below to physically separate ${dish.layers.length} ingredients`
                      : useScrollDriver
                        ? vi
                          ? `Cuộn hoặc bấm để tách ${dish.layers.length} lớp`
                          : `Scroll or tap to separate ${dish.layers.length} layers`
                        : vi
                          ? `Bấm vào món để tách ${dish.layers.length} lớp`
                          : `Tap dish to separate ${dish.layers.length} layers`}
                  </span>
                </button>
              )}
            </div>

            {/* Precision 2D Assembly Bar: scrub 0-100% smoothly & click directly on 2D food pieces */}
            <div className="dish-precision-bar">
              <label className="dish-precision-slider">
                <span>
                  {vi ? 'Tách / Ghép' : 'Explode / Assemble'}{' '}
                  <strong>{Math.round(effectiveExplode * 100)}%</strong>
                </span>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.01}
                  value={effectiveExplode}
                  onChange={(e) => handleScrubSlider(parseFloat(e.target.value))}
                  aria-label={vi ? `Tách ghép ${dish.name}` : `Explode or assemble ${dish.englishName}`}
                />
              </label>

              <div className="dish-precision-actions">
                <button
                  type="button"
                  className={`dish-act-pill ${!showPins ? 'is-active' : ''}`}
                  onClick={() => setShowPins((v) => !v)}
                  title={vi ? 'Ẩn nhãn để click trực tiếp trên từng nguyên liệu 2D' : 'Hide labels to click food directly'}
                >
                  {showPins ? <EyeOff size={13} className="inline mr-1" /> : <Eye size={13} className="inline mr-1" />}
                  {showPins ? (vi ? 'Ẩn nhãn' : 'Hide labels') : (vi ? 'Hiện nhãn' : 'Show labels')}
                </button>

                {hasPhysicalAssembly && (
                  <button
                    type="button"
                    className={`dish-act-pill ${purePngMode ? 'is-active' : ''}`}
                    onClick={() => setPurePngMode((v) => !v)}
                    title={
                      vi
                        ? `Chuyển giữa khớp ảnh chụp hoàn chỉnh và ghép thuần ${dish.layers.length} lớp PNG (0% đổi ảnh)`
                        : `Toggle pure ${dish.layers.length}-layer PNG stack vs photo match-cut`
                    }
                  >
                    {purePngMode
                      ? vi
                        ? `Thuần ${dish.layers.length} lớp PNG`
                        : `Pure ${dish.layers.length} PNGs`
                      : vi
                        ? 'Khớp ảnh gốc'
                        : 'Photo Match-Cut'}
                  </button>
                )}

                {manualProgress !== null && scrollMode && !reducedMotion && !isCompactViewport && (
                  <button
                    type="button"
                    className="dish-act-pill"
                    onClick={() => setManualProgress(null)}
                  >
                    {vi ? 'Theo cuộn' : 'Follow scroll'}
                  </button>
                )}
              </div>
            </div>
          </div>

          <div className="dish-side">
            <span className="dish-sticker">{dish.sticker}</span>
            <h2>{vi ? dish.name : dish.englishName}</h2>
            <p className="dish-tagline">{dish.tagline}</p>
            <p className="dish-price">
              {dish.priceRangeVnd}
              {dish.vegFriendly && (vi ? ' · Có bản chay' : ' · Vegetarian option')}
            </p>

            {/* Live Act Narrative Card: swaps cleanly between Dish Origin (Act 0) and Active Ingredient Layer (Acts 1..N) */}
            {isExpanded && activeLayer ? (
              <div key={activeLayer.id} className="dish-layer dish-layer-animate" aria-live="polite">
                <div className="dish-layer-kicker">
                  <span>{vi ? `Lớp 0${activeLayerIndex + 1} / 0${dish.layers.length}` : `Layer 0${activeLayerIndex + 1} / 0${dish.layers.length}`}</span>
                  <span>·</span>
                  <span>{activeLayer.role}</span>
                </div>
                <h3>{vi ? activeLayer.label : activeLayer.englishLabel}</h3>
                <p>{activeLayer.detail}</p>
                {activeLayer.composition && (
                  <p>
                    <strong>{vi ? 'Thành phần:' : 'Made of:'}</strong> {activeLayer.composition}
                  </p>
                )}
                {activeLayer.preparation && (
                  <p>
                    <strong>{vi ? 'Chế biến:' : 'Method:'}</strong> {activeLayer.preparation}
                  </p>
                )}
                {activeLayer.flavorNote && (
                  <p className="dish-flavor-note">
                    <Sparkles size={13} aria-hidden="true" />
                    <span>{activeLayer.flavorNote}</span>
                  </p>
                )}
              </div>
            ) : (
              <div className="dish-intro-card">
                <p>
                  <strong>{vi ? 'Nguồn gốc:' : 'Origin:'}</strong> {dish.origin}
                </p>
                <p>
                  <strong>{vi ? 'Giờ ăn ngon:' : 'Best time:'}</strong> {dish.bestTimeToEat}
                </p>
              </div>
            )}

            <div className="action-row">
              <button
                type="button"
                className="btn-plate"
                aria-expanded={isExpanded}
                onClick={handleToggleExpand}
              >
                {isExpanded
                  ? vi
                    ? 'Ghép lại món'
                    : 'Reassemble dish'
                  : vi
                    ? `Tách ${dish.layers.length} lớp`
                    : `Pull apart ${dish.layers.length} layers`}
              </button>
              <button type="button" className="btn-line" onClick={onOpen}>
                {vi ? 'Tìm quán gần bạn' : 'Find places'}
                {poiCount > 0 && ` (${poiCount})`}
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Full Culinary Dossier (History, Regional Identity, 5-axis Taste, Variants, Nutrition) right below each dish */}
      <div className="dish-notes-wrap">
        <DishNotes dish={dish} />
      </div>
    </section>
  )
}

function StreetFoodRail({
  dishes,
  countByDish,
  loadingPois,
  onSelect,
}: {
  dishes: VietnameseDish[]
  countByDish: Record<string, number>
  loadingPois: boolean
  onSelect: (dish: VietnameseDish) => void
}) {
  const vi = useTranslation().locale === 'vi'
  const railRef = useRef<HTMLDivElement>(null)
  const [railProgress, setRailProgress] = useState(0)

  const handleRailScroll = () => {
    const el = railRef.current
    if (!el) return
    const max = Math.max(1, el.scrollWidth - el.clientWidth)
    setRailProgress(Math.min(1, Math.max(0, el.scrollLeft / max)))
  }

  const nudgeRail = (dir: -1 | 1) => {
    const el = railRef.current
    if (!el) return
    el.scrollBy({ left: dir * Math.max(300, el.clientWidth * 0.7), behavior: 'smooth' })
  }

  return (
    <section className="dish-rail-section" aria-label={vi ? 'Khám phá thêm ẩm thực đường phố' : 'More Saigon street dishes'}>
      <div className="dish-rail-head">
        <div>
          <span className="dish-rail-kicker">{vi ? 'CUỘN NGANG KHÁM PHÁ' : 'HORIZONTAL RAIL'}</span>
          <h2>
            {vi
              ? `${dishes.length} món đường phố Sài Gòn không thể bỏ lỡ`
              : `${dishes.length} more Saigon street classics`}
          </h2>
        </div>
        <div className="dish-rail-controls">
          <button type="button" className="dish-rail-btn" onClick={() => nudgeRail(-1)} aria-label={vi ? 'Cuộn trái' : 'Scroll left'}>
            <ChevronLeft size={18} />
          </button>
          <button type="button" className="dish-rail-btn" onClick={() => nudgeRail(1)} aria-label={vi ? 'Cuộn phải' : 'Scroll right'}>
            <ChevronRight size={18} />
          </button>
        </div>
      </div>

      <div ref={railRef} className="dish-rail" onScroll={handleRailScroll}>
        {dishes.map((dish, idx) => (
          <button
            key={dish.id}
            type="button"
            className="dish-rail-card"
            data-hue={DISH_HUE[dish.id] ?? 'orange'}
            onClick={() => onSelect(dish)}
          >
            <div className="dish-rail-card-top">
              <span className="dish-rail-num">{String(HERO_DISHES.length + idx + 1).padStart(2, '0')}</span>
              <span className="dish-rail-sticker">{dish.sticker}</span>
            </div>
            <h3>{vi ? dish.name : dish.englishName}</h3>
            <p className="dish-rail-tagline">{dish.tagline}</p>
            <ul className="dish-rail-ingredients">
              {dish.layers.slice(0, 3).map((l) => (
                <li key={l.id}>{vi ? l.label : l.englishLabel}</li>
              ))}
            </ul>
            <div className="dish-rail-foot">
              <strong>{dish.priceRangeVnd}</strong>
              <span>
                {!loadingPois && (countByDish[dish.id] ?? 0) > 0
                  ? vi
                    ? `${countByDish[dish.id]} quán thực tế →`
                    : `${countByDish[dish.id]} places →`
                  : vi
                    ? 'Xem hồ sơ món →'
                    : 'Open dossier →'}
              </span>
            </div>
          </button>
        ))}
      </div>

      <div className="dish-rail-progress" aria-hidden="true">
        <span style={{ width: `${Math.max(18, Math.round(railProgress * 100))}%` }} />
      </div>
    </section>
  )
}

export function CuisinePage() {
  const vi = useTranslation().locale === 'vi'
  const { hash } = useLocation()
  const [pois, setPois] = useState<PublicPoiSummary[]>([])
  const [loadingPois, setLoadingPois] = useState(true)
  const [category, setCategory] = useState<CuisineCategory>('all')
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState<VietnameseDish | null>(null)
  const [scrollMode, setScrollMode] = useState(true)

  useEffect(() => {
    if (hash) document.getElementById(decodeURIComponent(hash.slice(1)))?.scrollIntoView()
  }, [hash])

  useEffect(() => {
    let active = true
    api
      .get<PublicPoiSummary[]>('/pois', { params: { scope: 'citywide' } })
      .then(({ data }) => {
        if (active && Array.isArray(data)) setPois(data)
      })
      .catch(() => {
        if (active) setPois([])
      })
      .finally(() => {
        if (active) setLoadingPois(false)
      })
    return () => {
      active = false
    }
  }, [])

  const countByDish = useMemo(
    () => Object.fromEntries(VIETNAMESE_DISHES.map((dish) => [dish.id, matchPoisForDish(dish, pois).exact.length])),
    [pois],
  )

  const menu = useMemo(() => {
    const q = query.trim().toLowerCase()
    return VIETNAMESE_DISHES.filter((dish) => {
      if (category === 'veg' ? !dish.vegFriendly : category !== 'all' && dish.category !== category) return false
      return (
        !q ||
        `${dish.name} ${dish.englishName} ${dish.tagline} ${dish.layers.map((l) => l.label).join(' ')}`
          .toLowerCase()
          .includes(q)
      )
    })
  }, [category, query])

  return (
    <div className="page-wrap cuisine">
      <header className="page-head cuisine-head">
        <h1>{vi ? 'Trong tô phở có gì?' : 'What is in a bowl of pho?'}</h1>
        <p>
          {vi
            ? 'Cuộn xuống để từng món ăn tự tách lớp 2.5D kèm chỉ dẫn nguyên liệu, lịch sử vùng miền và danh sách quán thực tế ở Sài Gòn.'
            : 'Scroll to watch each signature dish pull apart into 2.5D ingredient layers with leader lines, regional stories, and real Saigon places.'}
        </p>

        <div className="cuisine-head-controls">
          <nav className="action-row" aria-label={vi ? 'Đi tới món' : 'Jump to a dish'}>
            {HERO_DISHES.map((dish) => (
              <a key={dish.id} href={`#${dish.id}`} className="plate" data-hue={DISH_HUE[dish.id]}>
                {vi ? dish.name : dish.englishName}
              </a>
            ))}
          </nav>

          <div className="cuisine-mode-switch" role="group" aria-label={vi ? 'Chế độ tương tác' : 'Interaction mode'}>
            <button
              type="button"
              className={`chip ${scrollMode ? 'is-mode-active' : ''}`}
              aria-pressed={scrollMode}
              onClick={() => setScrollMode(true)}
            >
              <Layers size={14} aria-hidden="true" />
              <span>{vi ? 'Cuộn tách lớp (2.5D)' : 'Scroll explode (2.5D)'}</span>
            </button>
            <button
              type="button"
              className={`chip ${!scrollMode ? 'is-mode-active' : ''}`}
              aria-pressed={!scrollMode}
              onClick={() => setScrollMode(false)}
            >
              <MousePointerClick size={14} aria-hidden="true" />
              <span>{vi ? 'Xem gọn (Click)' : 'Compact (Click)'}</span>
            </button>
          </div>
        </div>
      </header>

      {HERO_DISHES.map((dish, idx) => (
        <DishStage
          key={dish.id}
          dish={dish}
          index={idx}
          poiCount={countByDish[dish.id] ?? 0}
          scrollMode={scrollMode}
          onOpen={() => setSelected(dish)}
        />
      ))}

      <StreetFoodRail
        dishes={RAIL_DISHES}
        countByDish={countByDish}
        loadingPois={loadingPois}
        onSelect={setSelected}
      />

      <section id="vietnamese-menu" className="dish-menu">
        <h2>{vi ? `Cả thực đơn, ${VIETNAMESE_DISHES.length} món` : `The full menu, ${VIETNAMESE_DISHES.length} dishes`}</h2>
        <label className="places-editorial-search">
          <Search size={18} aria-hidden="true" />
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={vi ? 'Tìm món hoặc nguyên liệu' : 'Search dishes or ingredients'}
            aria-label={vi ? 'Tìm món hoặc nguyên liệu' : 'Search dishes or ingredients'}
          />
        </label>
        <div className="category-pills-strip" role="group" aria-label={vi ? 'Nhóm món' : 'Dish types'}>
          {CUISINE_CATEGORIES.map((item) => (
            <button
              key={item.id}
              type="button"
              className="chip"
              aria-pressed={category === item.id}
              onClick={() => setCategory(item.id)}
            >
              {vi ? item.labelVi : item.labelEn}
            </button>
          ))}
        </div>
        {menu.length === 0 && (
          <p className="dish-sub">{vi ? 'Không có món nào khớp. Thử từ khóa khác.' : 'Nothing matches. Try another word.'}</p>
        )}
        <div className="dish-grid">
          {menu.map((dish) => (
            <button key={dish.id} type="button" onClick={() => setSelected(dish)}>
              {dish.assembledImage && (
                <span className="dish-thumb">
                  <img src={dish.assembledImage} alt="" loading="lazy" />
                </span>
              )}
              <strong>{vi ? dish.name : dish.englishName}</strong>
              <span>{dish.tagline}</span>
              <small>
                {dish.priceRangeVnd}
                {!loadingPois &&
                  countByDish[dish.id] > 0 &&
                  (vi ? `, ${countByDish[dish.id]} quán` : `, ${countByDish[dish.id]} places`)}
              </small>
            </button>
          ))}
        </div>
      </section>

      <DishPoiDrawer dish={selected} pois={pois} loadingPois={loadingPois} onClose={() => setSelected(null)} />
    </div>
  )
}
