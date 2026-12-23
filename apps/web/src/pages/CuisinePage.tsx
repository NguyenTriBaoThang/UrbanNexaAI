import { useEffect, useMemo, useState } from 'react'
import {
  ArrowDown,
  BookOpen,
  Clock,
  Flame,
  History,
  Info,
  Layers,
  Leaf,
  MapPin,
  Minimize2,
  Search,
  Sparkles,
  UtensilsCrossed,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import {
  CUISINE_CATEGORIES,
  VIETNAMESE_DISHES,
  type CuisineCategory,
  type VietnameseDish,
} from '../data/vietnameseCuisine'
import { ExplodedDishArtwork } from '../components/cuisine/ExplodedDishArtwork'
import {
  DishPoiDrawer,
  TasteProfileBars,
  matchPoisForDish,
  type PublicPoiSummary,
} from '../components/cuisine/DishPoiDrawer'
import './cuisine.css'

function HeroDishStage({
  dish,
  index,
  poiCount,
  onOpenDrawer,
}: {
  dish: VietnameseDish
  index: number
  poiCount: number
  onOpenDrawer: (dish: VietnameseDish) => void
}) {
  const [expanded, setExpanded] = useState(false)
  const [activeLayerId, setActiveLayerId] = useState<string | null>(dish.layers[0]?.id ?? null)
  const [dossierTab, setDossierTab] = useState<'ingredients' | 'history' | 'tasting'>('ingredients')

  const activeLayer = dish.layers.find((l) => l.id === activeLayerId) ?? dish.layers[0] ?? null

  const handleToggle = () => {
    setExpanded((prev) => {
      const next = !prev
      if (next && !activeLayerId && dish.layers[0]) {
        setActiveLayerId(dish.layers[0].id)
      }
      return next
    })
  }

  return (
    <section id={dish.id} className="mx-auto max-w-7xl px-4 py-8 sm:px-8 lg:py-10">
      <div className="cuisine-stage-card">
        {/* Top Editorial Meta Bar on UrbanNexaAI Sheet */}
        <div
          className="flex flex-wrap items-center justify-between gap-3 px-6 py-4"
          style={{ borderBottom: '1px solid var(--nx-line)' }}
        >
          <div className="flex flex-wrap items-center gap-3">
            <span
              className="font-mono text-xs font-bold uppercase tracking-[0.16em]"
              style={{ color: 'var(--nx-gold)' }}
            >
              0{index + 1} / 04 · ẨM THỰC BIỂU TƯỢNG
            </span>
            <span
              className="rounded-md px-2.5 py-0.5 text-xs font-bold"
              style={{ backgroundColor: dish.backdropStart, color: '#ffffff' }}
            >
              {dish.sticker}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs font-semibold" style={{ color: 'var(--nx-muted)' }}>
            <span
              className="rounded-md px-2.5 py-1"
              style={{ border: '1px solid var(--nx-line)', background: 'var(--nx-paper)', color: 'var(--nx-ink)' }}
            >
              {dish.priceRangeVnd}
            </span>
            {dish.spice > 0 && (
              <span
                className="inline-flex items-center gap-0.5 rounded-md px-2 py-1"
                style={{ border: '1px solid var(--nx-line)', background: 'var(--nx-paper)', color: 'var(--nx-gold)' }}
              >
                {Array.from({ length: dish.spice }).map((_, i) => (
                  <Flame key={i} className="h-3.5 w-3.5" />
                ))}
              </span>
            )}
            {dish.vegFriendly && (
              <span
                className="inline-flex items-center gap-1 rounded-md px-2 py-1"
                style={{ border: '1px solid var(--nx-line)', background: 'var(--nx-paper)', color: 'var(--nx-accent)' }}
              >
                <Leaf className="h-3.5 w-3.5" /> Có bản chay
              </span>
            )}
          </div>
        </div>

        {/* Title & Editorial Intro */}
        <div className="grid gap-4 px-6 pb-5 pt-6 lg:grid-cols-12 lg:items-end">
          <div className="lg:col-span-7">
            <h2
              className="cuisine-serif text-3xl font-semibold leading-[1.08] tracking-tight sm:text-4xl lg:text-[44px]"
              style={{ color: 'var(--nx-ink)' }}
            >
              {dish.name}{' '}
              <span className="block text-xl font-normal italic sm:text-2xl" style={{ color: 'var(--nx-gold)' }}>
                {dish.headline[0]} {dish.headline[1]}
              </span>
            </h2>
          </div>
          <div className="lg:col-span-5">
            <p className="text-sm leading-relaxed" style={{ color: 'var(--nx-muted)' }}>
              {dish.tagline}
            </p>
          </div>
        </div>

        {/* Framed Interactive Stage: Click Assembled Dish -> Exploded Transparent Layers */}
        <div className="px-6 pb-6">
          <div
            className="cuisine-canvas-frame relative text-white"
            style={{
              background: `radial-gradient(circle at 50% 48%, ${dish.backdropStart}, ${dish.backdropEnd})`,
            }}
          >
            {/* Collapse button when exploded */}
            {expanded && (
              <button
                type="button"
                onClick={handleToggle}
                className="absolute right-4 top-4 z-30 inline-flex items-center gap-1.5 rounded-lg border border-white/25 bg-[#102722]/85 px-3 py-1.5 text-xs font-bold text-[#fffefa] shadow-lg backdrop-blur transition hover:bg-[#102722]"
              >
                <Minimize2 className="h-3.5 w-3.5" /> Thu gọn món ăn
              </button>
            )}

            <div className="relative mx-auto aspect-[16/9] w-full max-w-5xl">
              <ExplodedDishArtwork
                dishId={dish.id}
                dishName={dish.name}
                assembledImage={dish.assembledImage}
                layers={dish.layers}
                expanded={expanded}
                activeLayerId={activeLayerId}
                onToggleExpand={handleToggle}
                onSelectLayer={(id) => setActiveLayerId(id)}
              />

              {/* Desktop SVG Leader Lines (visible only when expanded) */}
              {expanded && (
                <svg
                  viewBox="0 0 100 100"
                  preserveAspectRatio="none"
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-0 z-20 hidden h-full w-full md:block"
                >
                  {dish.layers.map((layer) => {
                    const isActive = activeLayerId === layer.id
                    const midX = (layer.x + layer.targetX) / 2
                    return (
                      <g
                        key={layer.id}
                        style={{
                          opacity: isActive ? 1 : 0.72,
                          transition: 'opacity 250ms ease',
                        }}
                      >
                        <path
                          d={`M ${layer.x} ${layer.y} L ${midX} ${layer.y} L ${layer.targetX} ${layer.targetY}`}
                          fill="none"
                          stroke={isActive ? dish.accent : 'rgba(255,255,255,0.78)'}
                          strokeWidth={isActive ? '0.42' : '0.26'}
                        />
                        <circle
                          cx={layer.targetX}
                          cy={layer.targetY}
                          r={isActive ? '0.9' : '0.6'}
                          fill={isActive ? dish.accent : '#ffffff'}
                        />
                      </g>
                    )
                  })}
                </svg>
              )}

              {/* Desktop Clickable Ingredient Callouts (visible only when expanded) */}
              {expanded &&
                dish.layers.map((layer) => {
                  const isActive = activeLayerId === layer.id
                  return (
                    <button
                      key={layer.id}
                      type="button"
                      onMouseEnter={() => setActiveLayerId(layer.id)}
                      onClick={() => setActiveLayerId(layer.id)}
                      style={{
                        left: `${layer.x}%`,
                        top: `${layer.y}%`,
                        transform: `translate(-50%, -50%) scale(${isActive ? 1.05 : 1})`,
                      }}
                      className={`absolute hidden max-w-[220px] rounded-lg border px-3 py-1.5 text-left text-xs font-semibold shadow-md transition-all md:block ${
                        isActive
                          ? 'z-30 border-transparent bg-[#fffefa] text-[#122c26]'
                          : 'z-20 border-white/25 bg-[#102722]/85 text-[#f8f6ef] hover:bg-[#102722]'
                      }`}
                    >
                      <span className="block leading-tight">{layer.label}</span>
                      <span
                        className={`mt-0.5 block text-[10px] font-medium ${
                          isActive ? 'text-[#50635d]' : 'text-[#efc687]'
                        }`}
                      >
                        {layer.role}
                      </span>
                    </button>
                  )
                })}
            </div>

            {/* Mobile Ingredient Selector when expanded */}
            {expanded && (
              <div className="flex flex-wrap gap-1.5 px-4 pb-4 md:hidden">
                {dish.layers.map((layer) => {
                  const isActive = activeLayerId === layer.id
                  return (
                    <button
                      key={layer.id}
                      type="button"
                      onClick={() => setActiveLayerId(layer.id)}
                      className={`rounded-md px-3 py-1 text-xs font-semibold transition ${
                        isActive
                          ? 'bg-[#fffefa] text-[#122c26]'
                          : 'border border-white/25 bg-black/25 text-white'
                      }`}
                    >
                      {layer.label}
                    </button>
                  )
                })}
              </div>
            )}
          </div>

          {/* Bottom Strip: Active Ingredient Spotlight + Actions */}
          <div className="mt-5 flex flex-wrap items-center justify-between gap-4">
            {expanded && activeLayer ? (
              <div
                className="min-w-[260px] flex-1 rounded-xl p-4 text-xs"
                style={{ border: '1px solid var(--nx-line)', background: 'var(--nx-paper)' }}
              >
                <span className="font-bold uppercase tracking-wider" style={{ color: 'var(--nx-accent)' }}>
                  {activeLayer.role} · {activeLayer.label}
                </span>
                <p className="mt-1 leading-relaxed" style={{ color: 'var(--nx-ink)' }}>
                  {activeLayer.detail}
                </p>
                {activeLayer.composition && (
                  <p className="mt-1.5 leading-relaxed" style={{ color: 'var(--nx-muted)' }}>
                    <strong style={{ color: 'var(--nx-ink)' }}>Thành phần:</strong> {activeLayer.composition}
                  </p>
                )}
                {activeLayer.preparation && (
                  <p className="mt-1 leading-relaxed" style={{ color: 'var(--nx-muted)' }}>
                    <strong style={{ color: 'var(--nx-ink)' }}>Chế biến:</strong> {activeLayer.preparation}
                  </p>
                )}
                {activeLayer.flavorNote && (
                  <p className="mt-1 leading-relaxed" style={{ color: 'var(--nx-muted)' }}>
                    <strong style={{ color: 'var(--nx-gold)' }}>Hương vị:</strong> {activeLayer.flavorNote}
                  </p>
                )}
              </div>
            ) : (
              <p className="text-xs leading-relaxed" style={{ color: 'var(--nx-muted)' }}>
                Bấm trực tiếp vào hình <strong>{dish.name}</strong> phía trên để tách rời{' '}
                <strong>{dish.layers.length} lớp nguyên liệu</strong> bên trong và xem chi tiết hương vị.
              </p>
            )}

            <div className="flex flex-wrap items-center gap-2">
              <button type="button" onClick={handleToggle} className="cuisine-pill text-xs font-bold">
                <Layers className="h-3.5 w-3.5" />
                {expanded ? 'Thu gọn món ăn' : `Tách ${dish.layers.length} thành phần`}
              </button>
              <button
                type="button"
                onClick={() => onOpenDrawer(dish)}
                className="cuisine-pill cuisine-pill-primary px-4 py-2 text-xs font-bold"
              >
                <MapPin className="h-3.5 w-3.5" />
                Tìm quán {dish.name.split(' ')[0]} ({poiCount > 0 ? `${poiCount} POI` : 'Xem gợi ý'})
              </button>
            </div>
          </div>

          {/* Rich Culinary Dossier Tabs: Ingredients / History & Culture / Taste & Guide */}
          <div className="mt-6 pt-5" style={{ borderTop: '1px solid var(--nx-line)' }}>
            <div className="flex flex-wrap items-center gap-2" role="tablist" aria-label={`Hồ sơ chi tiết món ${dish.name}`}>
              <button
                type="button"
                role="tab"
                aria-selected={dossierTab === 'ingredients'}
                onClick={() => setDossierTab('ingredients')}
                className={`cuisine-pill text-xs ${dossierTab === 'ingredients' ? 'cuisine-pill-primary' : ''}`}
              >
                <UtensilsCrossed className="h-3.5 w-3.5" /> Chi tiết {dish.layers.length} nguyên liệu
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={dossierTab === 'history'}
                onClick={() => setDossierTab('history')}
                className={`cuisine-pill text-xs ${dossierTab === 'history' ? 'cuisine-pill-primary' : ''}`}
              >
                <History className="h-3.5 w-3.5" /> Lịch sử & Văn hóa
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={dossierTab === 'tasting'}
                onClick={() => setDossierTab('tasting')}
                className={`cuisine-pill text-xs ${dossierTab === 'tasting' ? 'cuisine-pill-primary' : ''}`}
              >
                <BookOpen className="h-3.5 w-3.5" /> Hương vị, Biến thể & Cách ăn
              </button>
            </div>

            {dossierTab === 'ingredients' && (
              <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {dish.layers.map((layer, idx) => {
                  const selected = expanded && activeLayerId === layer.id
                  return (
                    <button
                      key={layer.id}
                      type="button"
                      onClick={() => {
                        setExpanded(true)
                        setActiveLayerId(layer.id)
                      }}
                      className="rounded-xl p-4 text-left text-xs transition"
                      style={{
                        border: selected ? '1.5px solid var(--nx-accent)' : '1px solid var(--nx-line)',
                        background: 'var(--nx-paper)',
                      }}
                    >
                      <span className="font-mono text-[10px] font-bold uppercase tracking-wider" style={{ color: 'var(--nx-accent)' }}>
                        Lớp 0{idx + 1} · {layer.role}
                      </span>
                      <h3 className="cuisine-serif mt-0.5 text-base font-semibold" style={{ color: 'var(--nx-ink)' }}>
                        {layer.label}
                      </h3>
                      <p className="mt-1 leading-relaxed" style={{ color: 'var(--nx-muted)' }}>
                        {layer.composition || layer.detail}
                      </p>
                      {layer.preparation && (
                        <p className="mt-1.5 leading-relaxed" style={{ color: 'var(--nx-muted)' }}>
                          <strong style={{ color: 'var(--nx-ink)' }}>Bí quyết:</strong> {layer.preparation}
                        </p>
                      )}
                      {layer.flavorNote && (
                        <p className="mt-1.5 leading-relaxed" style={{ color: 'var(--nx-gold)' }}>
                          ✦ {layer.flavorNote}
                        </p>
                      )}
                    </button>
                  )
                })}
              </div>
            )}

            {dossierTab === 'history' && (
              <div className="mt-4 grid gap-4 lg:grid-cols-12">
                <div
                  className="space-y-2.5 rounded-xl p-4 text-xs lg:col-span-7"
                  style={{ border: '1px solid var(--nx-line)', background: 'var(--nx-paper)' }}
                >
                  <p className="font-bold uppercase tracking-wider" style={{ color: 'var(--nx-gold)' }}>
                    Câu chuyện hình thành & Bản sắc Sài Gòn
                  </p>
                  <p className="leading-relaxed" style={{ color: 'var(--nx-ink)' }}>
                    {dish.description}
                  </p>
                  <p className="leading-relaxed" style={{ color: 'var(--nx-muted)' }}>
                    <strong style={{ color: 'var(--nx-ink)' }}>Nguồn gốc:</strong> {dish.origin}
                  </p>
                  <p className="leading-relaxed" style={{ color: 'var(--nx-muted)' }}>
                    <strong style={{ color: 'var(--nx-ink)' }}>Khác biệt vùng miền:</strong> {dish.regionalIdentity}
                  </p>
                </div>
                <div
                  className="rounded-xl p-4 text-xs lg:col-span-5"
                  style={{ border: '1px solid var(--nx-line)', background: 'var(--nx-paper)' }}
                >
                  <p className="mb-3 font-bold uppercase tracking-wider" style={{ color: 'var(--nx-accent)' }}>
                    Dòng thời gian văn hóa
                  </p>
                  <ol className="space-y-3 border-l-2 pl-3.5" style={{ borderColor: 'var(--nx-line)' }}>
                    {dish.historyMilestones.map((m, i) => (
                      <li key={i}>
                        <span className="block font-mono text-[11px] font-bold" style={{ color: 'var(--nx-gold)' }}>
                          {m.period}
                        </span>
                        <span className="mt-0.5 block leading-relaxed" style={{ color: 'var(--nx-muted)' }}>
                          {m.note}
                        </span>
                      </li>
                    ))}
                  </ol>
                </div>
              </div>
            )}

            {dossierTab === 'tasting' && (
              <div className="mt-4 grid gap-4 lg:grid-cols-12">
                <div
                  className="rounded-xl p-4 text-xs lg:col-span-5"
                  style={{ border: '1px solid var(--nx-line)', background: 'var(--nx-paper)' }}
                >
                  <p className="mb-3 font-bold uppercase tracking-wider" style={{ color: 'var(--nx-accent)' }}>
                    Biểu đồ 5 tầng hương vị
                  </p>
                  <TasteProfileBars profile={dish.tasteProfile} />
                </div>
                <div
                  className="space-y-3 rounded-xl p-4 text-xs lg:col-span-7"
                  style={{ border: '1px solid var(--nx-line)', background: 'var(--nx-paper)' }}
                >
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div>
                      <p className="flex items-center gap-1.5 font-bold uppercase tracking-wider" style={{ color: 'var(--nx-gold)' }}>
                        <Clock className="h-3.5 w-3.5" /> Khung giờ ăn chuẩn
                      </p>
                      <p className="mt-1 leading-relaxed" style={{ color: 'var(--nx-muted)' }}>
                        {dish.bestTimeToEat}
                      </p>
                    </div>
                    <div>
                      <p className="font-bold uppercase tracking-wider" style={{ color: 'var(--nx-accent)' }}>
                        Cách ăn như người bản địa
                      </p>
                      <p className="mt-1 leading-relaxed" style={{ color: 'var(--nx-muted)' }}>
                        {dish.eatingTip}
                      </p>
                    </div>
                  </div>
                  <div>
                    <p className="mb-1.5 font-bold uppercase tracking-wider" style={{ color: 'var(--nx-ink)' }}>
                      Các biến thể phổ biến khi gọi món
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {dish.variants.map((v) => (
                        <span
                          key={v}
                          className="rounded-md px-2.5 py-1 text-[11px] font-medium"
                          style={{ border: '1px solid var(--nx-line)', background: 'var(--nx-sheet)', color: 'var(--nx-ink)' }}
                        >
                          {v}
                        </span>
                      ))}
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-x-4 gap-y-1 pt-1" style={{ color: 'var(--nx-muted)' }}>
                    <span className="inline-flex items-center gap-1">
                      <Info className="h-3.5 w-3.5" style={{ color: 'var(--nx-accent)' }} />
                      <strong style={{ color: 'var(--nx-ink)' }}>Dinh dưỡng:</strong> {dish.nutritionSummary}
                    </span>
                    <span>
                      <strong style={{ color: 'var(--nx-ink)' }}>Lưu ý dị ứng:</strong> {dish.allergens.join(' · ')}
                    </span>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </section>
  )
}

export function CuisinePage() {
  const [pois, setPois] = useState<PublicPoiSummary[]>([])
  const [loadingPois, setLoadingPois] = useState(true)
  const [activeCategory, setActiveCategory] = useState<CuisineCategory>('all')
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedDish, setSelectedDish] = useState<VietnameseDish | null>(null)

  useEffect(() => {
    let active = true
    setLoadingPois(true)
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

  const heroDishes = useMemo(() => VIETNAMESE_DISHES.filter((d) => d.hero), [])

  const poiCountByDish = useMemo(() => {
    const map: Record<string, number> = {}
    for (const dish of VIETNAMESE_DISHES) {
      map[dish.id] = matchPoisForDish(dish, pois).exact.length
    }
    return map
  }, [pois])

  const filteredMenu = useMemo(() => {
    const q = searchQuery.trim().toLowerCase()
    return VIETNAMESE_DISHES.filter((dish) => {
      if (activeCategory === 'veg' && !dish.vegFriendly) return false
      if (activeCategory !== 'all' && activeCategory !== 'veg' && dish.category !== activeCategory) {
        return false
      }
      if (!q) return true
      const text = `${dish.name} ${dish.englishName} ${dish.tagline} ${dish.layers.map((l) => l.label).join(' ')}`.toLowerCase()
      return text.includes(q)
    })
  }, [activeCategory, searchQuery])

  return (
    <div className="cuisine-page">
      {/* Editorial Intro Header */}
      <header className="cuisine-hero px-4 py-12 sm:px-8 lg:py-16">
        <div className="mx-auto max-w-7xl">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <span className="cuisine-eyebrow">
              <UtensilsCrossed className="h-3.5 w-3.5" /> Bản Đồ Vị Giác Việt Nam · UrbanNexaAI
            </span>
            <Link
              to="/explore"
              className="text-xs font-semibold underline"
              style={{ color: 'var(--nx-accent)' }}
            >
              Xem toàn bộ {pois.length || '1.097'} POI TP.HCM →
            </Link>
          </div>

          <h1
            className="cuisine-serif mt-5 max-w-4xl text-4xl font-semibold leading-[1.06] tracking-tight sm:text-5xl lg:text-[60px]"
            style={{ color: 'var(--nx-ink)' }}
          >
            Khám phá từng lớp vị Việt,{' '}
            <span className="italic" style={{ color: 'var(--nx-gold)' }}>
              tìm ngay quán chuẩn gần bạn.
            </span>
          </h1>
          <p className="mt-4 max-w-2xl text-sm leading-relaxed sm:text-base" style={{ color: 'var(--nx-muted)' }}>
            Bấm trực tiếp vào từng món ăn biểu tượng của Sài Gòn và Việt Nam để tách rời các lớp nguyên liệu bên trong, khám phá bí quyết hương vị và tìm ngay các quán thực tế trong kho POI của UrbanNexaAI.
          </p>

          {/* Quick Jump Pills */}
          <div className="mt-7 flex flex-wrap items-center gap-2">
            {heroDishes.map((d) => (
              <a key={d.id} href={`#${d.id}`} className="cuisine-pill">
                {d.name}
              </a>
            ))}
            <a href="#vietnamese-menu" className="cuisine-pill cuisine-pill-primary">
              <ArrowDown className="h-3.5 w-3.5" /> Thực đơn đầy đủ ({VIETNAMESE_DISHES.length} món)
            </a>
          </div>
        </div>
      </header>

      {/* Subtle Forest & Sand Editorial Ribbon */}
      <div className="cuisine-marquee overflow-hidden py-2.5">
        <div className="whitespace-nowrap text-center">
          PHỞ BÒ SÀI GÒN · BÁNH MÌ GIÒN RỤM · CƠM TẤM SƯỜN BÌ CHẢ · CÀ PHÊ SỮA ĐÁ PHIN NHÔM · ỐC ĐÊM · HỦ TIẾU NAM VANG · BÁNH XÈO MIỀN TÂY
        </div>
      </div>

      {/* 4 Signature Click-to-Explode Dish Stages */}
      <main className="py-4">
        {heroDishes.map((dish, idx) => (
          <HeroDishStage
            key={dish.id}
            dish={dish}
            index={idx}
            poiCount={poiCountByDish[dish.id] ?? 0}
            onOpenDrawer={setSelectedDish}
          />
        ))}

        {/* Full Filterable Vietnamese Menu + Live POI Connector */}
        <section
          id="vietnamese-menu"
          className="mx-auto mt-8 max-w-7xl px-4 py-14 sm:px-8"
          style={{ borderTop: '1px solid var(--nx-line)' }}
        >
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <span
                className="font-mono text-xs font-bold uppercase tracking-[0.16em]"
                style={{ color: 'var(--nx-gold)' }}
              >
                THỰC ĐƠN KHÁM PHÁ & TÌM QUÁN
              </span>
              <h2
                className="cuisine-serif mt-1 text-3xl font-semibold tracking-tight sm:text-4xl"
                style={{ color: 'var(--nx-ink)' }}
              >
                Danh sách món ăn Việt Nam
              </h2>
            </div>

            <div className="relative w-full sm:w-72">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2"
                style={{ color: 'var(--nx-muted)' }}
              />
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Tìm món ăn hoặc nguyên liệu…"
                aria-label="Tìm món ăn hoặc nguyên liệu"
                className="cuisine-input py-2.5 pl-9 pr-3"
              />
            </div>
          </div>

          {/* Category Filter Tabs */}
          <div className="mt-6 flex flex-wrap gap-2" role="tablist" aria-label="Danh mục món Việt">
            {CUISINE_CATEGORIES.map((cat) => {
              const active = activeCategory === cat.id
              return (
                <button
                  key={cat.id}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => setActiveCategory(cat.id)}
                  className={`cuisine-pill ${active ? 'cuisine-pill-primary' : ''}`}
                >
                  {cat.labelVi}
                </button>
              )
            })}
          </div>

          {/* Dish Cards Grid */}
          <div className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {filteredMenu.map((dish) => {
              const exactCount = poiCountByDish[dish.id] ?? 0
              const cardPhoto = dish.assembledImage
              return (
                <article key={dish.id} className="cuisine-menu-card group flex flex-col overflow-hidden">
                  <div
                    className="relative overflow-hidden p-5 text-white"
                    style={{
                      background: `linear-gradient(135deg, ${dish.backdropStart}, ${dish.backdropEnd})`,
                    }}
                  >
                    <div className="relative z-10 flex items-center justify-between gap-2 text-[11px] font-bold">
                      <span
                        className="rounded-md px-2.5 py-0.5 text-[#102722]"
                        style={{ backgroundColor: dish.accent }}
                      >
                        {dish.sticker}
                      </span>
                      <span className="rounded-md bg-black/25 px-2.5 py-0.5">{dish.priceRangeVnd}</span>
                    </div>
                    {cardPhoto && (
                      <div className="mt-3 aspect-[16/9] overflow-hidden rounded-lg bg-black/15">
                        <img
                          src={cardPhoto}
                          alt={dish.name}
                          loading="lazy"
                          className="h-full w-full object-cover transition duration-300 group-hover:scale-105"
                        />
                      </div>
                    )}
                    <h3 className="cuisine-serif mt-3 text-2xl font-semibold tracking-tight">{dish.name}</h3>
                    <p className="text-xs text-white/80">{dish.englishName}</p>
                  </div>

                  <div className="flex flex-1 flex-col p-5">
                    <p className="text-xs leading-relaxed" style={{ color: 'var(--nx-muted)' }}>
                      {dish.tagline}
                    </p>

                    <div className="mt-4 flex flex-wrap gap-1.5">
                      {dish.layers.slice(0, 4).map((layer) => (
                        <span
                          key={layer.id}
                          className="rounded-md px-2 py-1 text-[11px]"
                          style={{
                            border: '1px solid var(--nx-line)',
                            background: 'var(--nx-paper)',
                            color: 'var(--nx-ink)',
                          }}
                        >
                          {layer.label}
                        </span>
                      ))}
                    </div>

                    <div
                      className="mt-auto flex items-center justify-between gap-2 pt-4"
                      style={{ borderTop: '1px solid var(--nx-line)', marginTop: '16px' }}
                    >
                      <span
                        className="inline-flex items-center gap-1 text-xs font-semibold"
                        style={{ color: 'var(--nx-accent)' }}
                      >
                        <MapPin className="h-3.5 w-3.5" />
                        {loadingPois
                          ? 'Đang dò quán…'
                          : exactCount > 0
                            ? `${exactCount} quán khớp`
                            : 'Có quán gợi ý'}
                      </span>
                      <button
                        type="button"
                        onClick={() => setSelectedDish(dish)}
                        className="cuisine-pill cuisine-pill-primary text-xs"
                      >
                        <Sparkles className="h-3.5 w-3.5" /> Thành phần & Quán
                      </button>
                    </div>
                  </div>
                </article>
              )
            })}
          </div>
        </section>
      </main>

      {/* Slide-over Ingredient & Live POI Discovery Drawer */}
      <DishPoiDrawer
        dish={selectedDish}
        pois={pois}
        loadingPois={loadingPois}
        onClose={() => setSelectedDish(null)}
      />
    </div>
  )
}
