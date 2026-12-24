import { useEffect, useMemo, useState } from 'react'
import { Search } from 'lucide-react'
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
import { useTranslation } from '../i18n'
import './cuisine.css'

const DISH_HUE: Record<string, string> = { 'pho-bo': 'orange', 'com-tam': 'teal', 'banh-mi': 'gold', 'ca-phe-sua-da': 'plum' }
const HERO_DISHES = VIETNAMESE_DISHES.filter((dish) => dish.hero)

function DishStage({ dish, poiCount, onOpen }: { dish: VietnameseDish; poiCount: number; onOpen: () => void }) {
  const vi = useTranslation().locale === 'vi'
  const [expanded, setExpanded] = useState(false)
  const [activeId, setActiveId] = useState<string | null>(dish.layers[0]?.id ?? null)
  const active = dish.layers.find((layer) => layer.id === activeId) ?? dish.layers[0]

  return (
    <section id={dish.id} className="dish" data-hue={DISH_HUE[dish.id]}>
      <div className="dish-stage">
        <ExplodedDishArtwork
          dishId={dish.id}
          dishName={dish.name}
          assembledImage={dish.assembledImage}
          layers={dish.layers}
          expanded={expanded}
          activeLayerId={activeId}
          onToggleExpand={() => setExpanded(!expanded)}
          onSelectLayer={setActiveId}
        />
        {expanded && (
          <>
            <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
              {dish.layers.map((layer) => (
                <path
                  key={layer.id}
                  className={layer.id === activeId ? 'is-active' : ''}
                  d={`M ${layer.x} ${layer.y} H ${(layer.x + layer.targetX) / 2} L ${layer.targetX} ${layer.targetY}`}
                />
              ))}
            </svg>
            {dish.layers.map((layer) => (
              <button
                key={layer.id}
                type="button"
                className="plate"
                style={{ left: `${layer.x}%`, top: `${layer.y}%` }}
                aria-pressed={layer.id === activeId}
                onClick={() => setActiveId(layer.id)}
              >
                {vi ? layer.label : layer.englishLabel}
              </button>
            ))}
          </>
        )}
      </div>
      <div className="dish-side">
        <h2>{vi ? dish.name : dish.englishName}</h2>
        <p>{dish.tagline}</p>
        <p className="dish-price">{dish.priceRangeVnd}{dish.vegFriendly && (vi ? ', có bản chay' : ', vegetarian option')}</p>
        {expanded && active && (
          <div className="dish-layer" aria-live="polite">
            <h3>{vi ? active.label : active.englishLabel}</h3>
            <p>{active.detail}</p>
            {active.composition && <p><strong>{vi ? 'Gồm:' : 'Made of:'}</strong> {active.composition}</p>}
            {active.preparation && <p><strong>{vi ? 'Cách làm:' : 'Method:'}</strong> {active.preparation}</p>}
          </div>
        )}
        <div className="action-row">
          <button type="button" className="btn-plate" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
            {expanded ? (vi ? 'Ghép lại' : 'Put it back') : (vi ? `Tách ${dish.layers.length} lớp` : `Pull apart ${dish.layers.length} layers`)}
          </button>
          <button type="button" className="btn-line" onClick={onOpen}>
            {vi ? 'Tìm quán' : 'Find a place'}{poiCount > 0 && ` (${poiCount})`}
          </button>
        </div>
      </div>
      <DishNotes dish={dish} />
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

  // The page is lazy-loaded, so the browser has already given up on the anchor by the time it renders.
  useEffect(() => { if (hash) document.getElementById(decodeURIComponent(hash.slice(1)))?.scrollIntoView() }, [hash])

  useEffect(() => {
    let active = true
    api
      .get<PublicPoiSummary[]>('/pois', { params: { scope: 'citywide' } })
      .then(({ data }) => { if (active && Array.isArray(data)) setPois(data) })
      .catch(() => { if (active) setPois([]) })
      .finally(() => { if (active) setLoadingPois(false) })
    return () => { active = false }
  }, [])

  const countByDish = useMemo(
    () => Object.fromEntries(VIETNAMESE_DISHES.map((dish) => [dish.id, matchPoisForDish(dish, pois).exact.length])),
    [pois],
  )

  const menu = useMemo(() => {
    const q = query.trim().toLowerCase()
    return VIETNAMESE_DISHES.filter((dish) => {
      if (category === 'veg' ? !dish.vegFriendly : category !== 'all' && dish.category !== category) return false
      return !q || `${dish.name} ${dish.englishName} ${dish.tagline} ${dish.layers.map((l) => l.label).join(' ')}`.toLowerCase().includes(q)
    })
  }, [category, query])

  return (
    <div className="page-wrap cuisine">
      <header className="page-head">
        <h1>{vi ? 'Trong tô phở có gì?' : 'What is in a bowl of pho?'}</h1>
        <p>{vi ? 'Bấm vào món để tách từng lớp nguyên liệu, rồi tìm quán gần bạn.' : 'Tap a dish to pull its ingredients apart, then find a place near you.'}</p>
        <nav className="action-row" aria-label={vi ? 'Đi tới món' : 'Jump to a dish'}>
          {HERO_DISHES.map((dish) => <a key={dish.id} href={`#${dish.id}`} className="plate">{vi ? dish.name : dish.englishName}</a>)}
        </nav>
      </header>

      {HERO_DISHES.map((dish) => (
        <DishStage key={dish.id} dish={dish} poiCount={countByDish[dish.id] ?? 0} onOpen={() => setSelected(dish)} />
      ))}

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
            <button key={item.id} type="button" className="chip" aria-pressed={category === item.id} onClick={() => setCategory(item.id)}>
              {vi ? item.labelVi : item.labelEn}
            </button>
          ))}
        </div>
        {menu.length === 0 && <p className="dish-sub">{vi ? 'Không có món nào khớp. Thử từ khóa khác.' : 'Nothing matches. Try another word.'}</p>}
        <div className="dish-grid">
          {menu.map((dish) => (
            <button key={dish.id} type="button" onClick={() => setSelected(dish)}>
              {dish.assembledImage && <span className="dish-thumb"><img src={dish.assembledImage} alt="" loading="lazy" /></span>}
              <strong>{vi ? dish.name : dish.englishName}</strong>
              <span>{dish.tagline}</span>
              <small>
                {dish.priceRangeVnd}
                {!loadingPois && countByDish[dish.id] > 0 && (vi ? `, ${countByDish[dish.id]} quán` : `, ${countByDish[dish.id]} places`)}
              </small>
            </button>
          ))}
        </div>
      </section>

      <DishPoiDrawer dish={selected} pois={pois} loadingPois={loadingPois} onClose={() => setSelected(null)} />
    </div>
  )
}
