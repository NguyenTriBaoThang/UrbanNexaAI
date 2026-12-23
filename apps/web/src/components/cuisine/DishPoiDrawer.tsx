import { useMemo } from 'react'
import {
  Clock,
  Flame,
  History,
  Info,
  Leaf,
  MapPin,
  Navigation,
  Search,
  Sparkles,
  UtensilsCrossed,
  X,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import type { TasteProfile, VietnameseDish } from '../../data/vietnameseCuisine'

export interface PublicPoiSummary {
  id: string
  name: string
  category: string
  district: string | null
  address: string | null
  latitude: number
  longitude: number
  opening_hours?: string | null
  description?: string | null
}

function normalizeVi(text: string): string {
  return text
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/đ/gi, 'd')
    .toLowerCase()
}

export function matchPoisForDish(
  dish: VietnameseDish,
  allPois: PublicPoiSummary[],
): { exact: PublicPoiSummary[]; suggested: PublicPoiSummary[] } {
  const normKeywords = dish.poiKeywords.map(normalizeVi)
  const exact: PublicPoiSummary[] = []
  const suggested: PublicPoiSummary[] = []

  for (const poi of allPois) {
    const haystack = normalizeVi(`${poi.name} ${poi.description || ''} ${poi.address || ''}`)
    if (normKeywords.some((kw) => kw && haystack.includes(kw))) {
      exact.push(poi)
    } else if (dish.poiFallbackCategories.includes(poi.category)) {
      suggested.push(poi)
    }
  }
  return { exact, suggested }
}

const TASTE_LABELS: Array<{ key: keyof TasteProfile; label: string }> = [
  { key: 'umami', label: 'Đậm đà (Umami)' },
  { key: 'aroma', label: 'Hương thơm thảo mộc / nướng' },
  { key: 'richness', label: 'Độ béo ngậy' },
  { key: 'sweetness', label: 'Ngọt thanh' },
  { key: 'acidity', label: 'Chua dịu cân bằng' },
]

export function TasteProfileBars({ profile }: { profile: TasteProfile }) {
  return (
    <div className="space-y-2">
      {TASTE_LABELS.map(({ key, label }) => {
        const val = profile[key]
        return (
          <div key={key} className="grid grid-cols-12 items-center gap-2 text-xs">
            <span className="col-span-5 font-medium" style={{ color: 'var(--nx-ink)' }}>
              {label}
            </span>
            <div
              className="col-span-5 h-2 overflow-hidden rounded-full"
              style={{ background: 'var(--nx-line)' }}
            >
              <div
                className="h-full rounded-full transition-all duration-500"
                style={{
                  width: `${(val / 5) * 100}%`,
                  background: 'var(--nx-accent)',
                }}
              />
            </div>
            <span className="col-span-2 text-right font-mono text-[11px]" style={{ color: 'var(--nx-muted)' }}>
              {val}/5
            </span>
          </div>
        )
      })}
    </div>
  )
}

interface DishPoiDrawerProps {
  dish: VietnameseDish | null
  pois: PublicPoiSummary[]
  loadingPois: boolean
  onClose: () => void
}

export function DishPoiDrawer({ dish, pois, loadingPois, onClose }: DishPoiDrawerProps) {
  const matched = useMemo(
    () => (dish ? matchPoisForDish(dish, pois) : { exact: [], suggested: [] }),
    [dish, pois],
  )

  if (!dish) return null

  const displayPois = matched.exact.length > 0 ? matched.exact.slice(0, 12) : matched.suggested.slice(0, 8)
  const isExact = matched.exact.length > 0

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/55 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label={`Chi tiết món ${dish.name}`}
      onClick={onClose}
    >
      <div
        className="cuisine-drawer flex h-full w-full max-w-2xl flex-col overflow-y-auto shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Editorial Colored Header */}
        <div
          className="relative px-6 pb-6 pt-7 text-white"
          style={{
            background: `linear-gradient(135deg, ${dish.backdropStart}, ${dish.backdropEnd})`,
          }}
        >
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng bảng chi tiết món ăn"
            className="absolute right-4 top-4 rounded-lg bg-black/25 p-2 text-white transition hover:bg-black/45"
          >
            <X className="h-5 w-5" />
          </button>

          <div className="flex flex-wrap items-center gap-2 text-xs font-semibold">
            <span
              className="rounded-md px-2.5 py-0.5 font-bold text-[#102722]"
              style={{ backgroundColor: dish.accent }}
            >
              {dish.sticker}
            </span>
            <span className="rounded-md bg-black/25 px-2.5 py-0.5">{dish.priceRangeVnd}</span>
            {dish.vegFriendly && (
              <span className="inline-flex items-center gap-1 rounded-md bg-white/15 px-2.5 py-0.5 text-white">
                <Leaf className="h-3.5 w-3.5" /> Có bản chay
              </span>
            )}
            {dish.spice > 0 && (
              <span className="inline-flex items-center gap-0.5 rounded-md bg-black/25 px-2.5 py-0.5 text-amber-200">
                {Array.from({ length: dish.spice }).map((_, i) => (
                  <Flame key={i} className="h-3.5 w-3.5" />
                ))}
                Độ cay {dish.spice}/3
              </span>
            )}
          </div>

          <h2 className="cuisine-serif mt-3 text-3xl font-semibold tracking-tight">{dish.name}</h2>
          <p className="text-sm text-white/80">
            {dish.englishName} · {dish.portion}
          </p>
          <p className="mt-3 text-sm leading-relaxed text-white/95">{dish.description}</p>
        </div>

        {/* Body using UrbanNexaAI Paper/Sheet/Ink Tokens */}
        <div className="space-y-6 p-6">
          {/* History & Cultural Identity */}
          <div className="cuisine-subcard space-y-3 p-4 text-xs">
            <h3 className="flex items-center gap-2 font-bold uppercase tracking-[0.14em]" style={{ color: 'var(--nx-gold)' }}>
              <History className="h-4 w-4" /> Lịch sử & Bản sắc Văn hóa
            </h3>
            <p className="leading-relaxed" style={{ color: 'var(--nx-ink)' }}>
              <strong>Nguồn gốc:</strong> {dish.origin}
            </p>
            <p className="leading-relaxed" style={{ color: 'var(--nx-muted)' }}>
              <strong>Dấu ấn Sài Gòn:</strong> {dish.regionalIdentity}
            </p>
            {dish.historyMilestones.length > 0 && (
              <ol className="space-y-2 border-l-2 pl-3" style={{ borderColor: 'var(--nx-line)' }}>
                {dish.historyMilestones.map((m, idx) => (
                  <li key={idx}>
                    <span className="font-bold" style={{ color: 'var(--nx-accent)' }}>
                      {m.period}:
                    </span>{' '}
                    <span style={{ color: 'var(--nx-muted)' }}>{m.note}</span>
                  </li>
                ))}
              </ol>
            )}
          </div>

          {/* Taste Profile & Eating Tips */}
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="cuisine-subcard p-4 text-xs">
              <p className="mb-3 font-bold uppercase tracking-wider" style={{ color: 'var(--nx-accent)' }}>
                Biểu đồ 5 tầng hương vị
              </p>
              <TasteProfileBars profile={dish.tasteProfile} />
            </div>
            <div className="cuisine-subcard space-y-2.5 p-4 text-xs">
              <div>
                <p className="flex items-center gap-1.5 font-bold uppercase tracking-wider" style={{ color: 'var(--nx-gold)' }}>
                  <Clock className="h-3.5 w-3.5" /> Khung giờ ngon nhất
                </p>
                <p className="mt-1 leading-relaxed" style={{ color: 'var(--nx-muted)' }}>
                  {dish.bestTimeToEat}
                </p>
              </div>
              <div>
                <p className="font-bold uppercase tracking-wider" style={{ color: 'var(--nx-accent)' }}>
                  Mẹo thưởng thức chuẩn vị
                </p>
                <p className="mt-1 leading-relaxed" style={{ color: 'var(--nx-muted)' }}>
                  {dish.eatingTip}
                </p>
              </div>
            </div>
          </div>

          {/* Popular Variants, Nutrition & Allergens */}
          <div className="cuisine-subcard space-y-3 p-4 text-xs">
            <p className="flex items-center gap-1.5 font-bold uppercase tracking-wider" style={{ color: 'var(--nx-ink)' }}>
              <Info className="h-3.5 w-3.5" style={{ color: 'var(--nx-accent)' }} /> Biến thể phổ biến & Dinh dưỡng
            </p>
            <div className="flex flex-wrap gap-1.5">
              {dish.variants.map((v) => (
                <span
                  key={v}
                  className="rounded-md px-2.5 py-1 text-[11px] font-medium"
                  style={{ border: '1px solid var(--nx-line)', background: 'var(--nx-paper)', color: 'var(--nx-ink)' }}
                >
                  {v}
                </span>
              ))}
            </div>
            <p style={{ color: 'var(--nx-muted)' }}>
              <strong style={{ color: 'var(--nx-ink)' }}>Dinh dưỡng tham khảo:</strong> {dish.nutritionSummary}
            </p>
            <p style={{ color: 'var(--nx-muted)' }}>
              <strong style={{ color: 'var(--nx-ink)' }}>Lưu ý dị ứng / chế độ ăn:</strong> {dish.allergens.join(' · ')}
            </p>
          </div>

          {/* Internal Ingredients Breakdown */}
          <div>
            <h3 className="flex items-center gap-2 text-xs font-bold uppercase tracking-[0.14em]" style={{ color: 'var(--nx-ink)' }}>
              <UtensilsCrossed className="h-4 w-4" style={{ color: 'var(--nx-gold)' }} />
              Chi tiết từng thành phần nguyên liệu ({dish.layers.length} lớp)
            </h3>
            <div className="mt-3 space-y-2.5">
              {dish.layers.map((layer, idx) => (
                <div key={layer.id} className="cuisine-subcard space-y-1.5 p-4 text-xs">
                  <span className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--nx-accent)' }}>
                    Lớp {idx + 1} · {layer.role}
                  </span>
                  <h4 className="cuisine-serif text-base font-semibold" style={{ color: 'var(--nx-ink)' }}>
                    {layer.label}
                  </h4>
                  <p className="text-[11px]" style={{ color: 'var(--nx-muted)' }}>
                    {layer.englishLabel}
                  </p>
                  <p className="leading-relaxed" style={{ color: 'var(--nx-ink)' }}>
                    {layer.detail}
                  </p>
                  {layer.composition && (
                    <p className="leading-relaxed" style={{ color: 'var(--nx-muted)' }}>
                      <strong style={{ color: 'var(--nx-ink)' }}>Thành phần:</strong> {layer.composition}
                    </p>
                  )}
                  {layer.preparation && (
                    <p className="leading-relaxed" style={{ color: 'var(--nx-muted)' }}>
                      <strong style={{ color: 'var(--nx-ink)' }}>Kỹ thuật chế biến:</strong> {layer.preparation}
                    </p>
                  )}
                  {layer.flavorNote && (
                    <p className="leading-relaxed" style={{ color: 'var(--nx-muted)' }}>
                      <strong style={{ color: 'var(--nx-gold)' }}>Cảm quan hương vị:</strong> {layer.flavorNote}
                    </p>
                  )}
                </div>
              ))}
            </div>
          </div>

          {/* Live Matching POIs from UrbanNexaAI Database */}
          <div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="flex items-center gap-2 text-xs font-bold uppercase tracking-[0.14em]" style={{ color: 'var(--nx-ink)' }}>
                <MapPin className="h-4 w-4" style={{ color: 'var(--nx-accent)' }} />
                {isExact
                  ? `Địa điểm bán ${dish.name} tại TP.HCM (${matched.exact.length} POI)`
                  : `Quán ẩm thực Sài Gòn gợi ý (${matched.suggested.length} POI)`}
              </h3>
              <Link
                to={`/explore?q=${encodeURIComponent(dish.poiKeywords[0] || dish.name)}`}
                className="cuisine-pill text-xs"
              >
                <Search className="h-3.5 w-3.5" /> Mở trên Explore →
              </Link>
            </div>

            {loadingPois ? (
              <p className="mt-3 text-xs" style={{ color: 'var(--nx-muted)' }}>
                Đang truy vấn danh sách POI thực tế từ hệ thống…
              </p>
            ) : displayPois.length === 0 ? (
              <p className="cuisine-subcard mt-3 p-4 text-xs" style={{ color: 'var(--nx-muted)' }}>
                Chưa tìm thấy quán khớp trong bộ dữ liệu hiện tại. Bạn có thể bấm nút Explore bên trên để khám phá thêm.
              </p>
            ) : (
              <div className="mt-3 space-y-2.5">
                {displayPois.map((poi) => (
                  <div
                    key={poi.id}
                    className="cuisine-subcard flex flex-wrap items-center justify-between gap-3 p-3.5"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <h4 className="truncate text-sm font-bold" style={{ color: 'var(--nx-ink)' }}>
                          {poi.name}
                        </h4>
                        {isExact && (
                          <span
                            className="shrink-0 rounded-full px-2 py-0.5 text-[10px] font-bold"
                            style={{
                              backgroundColor: 'var(--nx-accent)',
                              color: 'var(--nx-contrast)',
                            }}
                          >
                            Khớp món
                          </span>
                        )}
                      </div>
                      <p className="mt-0.5 truncate text-xs" style={{ color: 'var(--nx-muted)' }}>
                        {poi.address || poi.district || 'TP. Hồ Chí Minh'}
                      </p>
                      {poi.opening_hours && (
                        <p className="mt-0.5 text-[11px]" style={{ color: 'var(--nx-muted)' }}>
                          Giờ mở cửa: {poi.opening_hours}
                        </p>
                      )}
                    </div>
                    <div className="flex shrink-0 items-center gap-1.5">
                      <Link to={`/places/${poi.id}`} className="cuisine-pill text-xs">
                        Chi tiết POI
                      </Link>
                      <Link
                        to={`/directions?destLat=${poi.latitude}&destLon=${poi.longitude}&destName=${encodeURIComponent(poi.name)}`}
                        className="cuisine-pill cuisine-pill-primary text-xs"
                      >
                        <Navigation className="h-3.5 w-3.5" /> Chỉ đường
                      </Link>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="cuisine-subcard flex flex-wrap items-center justify-between gap-3 p-4 text-xs">
            <span className="inline-flex items-center gap-2" style={{ color: 'var(--nx-ink)' }}>
              <Sparkles className="h-4 w-4 shrink-0" style={{ color: 'var(--nx-gold)' }} />
              Muốn ghép món <strong>{dish.name}</strong> vào lịch trình du lịch Sài Gòn tự động?
            </span>
            <Link to="/chat" className="cuisine-pill cuisine-pill-primary text-xs">
              Hỏi AI Concierge
            </Link>
          </div>
        </div>
      </div>
    </div>
  )
}
