import { areaLabel } from '../../categories'
import { useEffect, useMemo, useRef } from 'react'
import { Navigation, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { TasteProfile, VietnameseDish } from '../../data/vietnameseCuisine'
import { useTranslation } from '../../i18n'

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

const TASTE_LABELS: Array<{ key: keyof TasteProfile; vi: string; en: string }> = [
  { key: 'umami', vi: 'Đậm đà', en: 'Savoury' },
  { key: 'aroma', vi: 'Thơm', en: 'Aromatic' },
  { key: 'richness', vi: 'Béo', en: 'Rich' },
  { key: 'sweetness', vi: 'Ngọt', en: 'Sweet' },
  { key: 'acidity', vi: 'Chua', en: 'Sour' },
]

/** History, taste and practical notes. Shared by the dish stage and the drawer. */
export function DishNotes({ dish }: { dish: VietnameseDish }) {
  const vi = useTranslation().locale === 'vi'
  return (
    <div className="dish-notes">
      <details>
        <summary>{vi ? 'Lịch sử và vùng miền' : 'History and regions'}</summary>
        <p>{dish.description}</p>
        <p>{dish.origin}</p>
        <p>{dish.regionalIdentity}</p>
        <dl>
          {dish.historyMilestones.map((m) => <div key={m.period}><dt>{m.period}</dt><dd>{m.note}</dd></div>)}
        </dl>
      </details>
      <details>
        <summary>{vi ? 'Hương vị và cách ăn' : 'Taste and how to eat it'}</summary>
        <dl className="dish-taste">
          {TASTE_LABELS.map((taste) => (
            <div key={taste.key}><dt>{vi ? taste.vi : taste.en}</dt><dd>{dish.tasteProfile[taste.key]}/5</dd></div>
          ))}
        </dl>
        <p>{dish.eatingTip}</p>
        <p><strong>{vi ? 'Giờ ăn:' : 'When:'}</strong> {dish.bestTimeToEat}</p>
        <p><strong>{vi ? 'Biến thể:' : 'Variants:'}</strong> {dish.variants.join(', ')}</p>
        <p><strong>{vi ? 'Dinh dưỡng tham khảo:' : 'Nutrition (estimate):'}</strong> {dish.nutritionSummary}</p>
        <p><strong>{vi ? 'Dị ứng:' : 'Allergens:'}</strong> {dish.allergens.join(', ')}</p>
      </details>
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
  const vi = useTranslation().locale === 'vi'
  const ref = useRef<HTMLDialogElement>(null)
  const matched = useMemo(
    () => (dish ? matchPoisForDish(dish, pois) : { exact: [], suggested: [] }),
    [dish, pois],
  )
  useEffect(() => { if (dish) ref.current?.showModal() }, [dish])

  if (!dish) return null

  const isExact = matched.exact.length > 0
  const shown = isExact ? matched.exact.slice(0, 12) : matched.suggested.slice(0, 8)

  return (
    <dialog
      ref={ref}
      className="dish-drawer"
      aria-label={dish.name}
      onClose={onClose}
      onClick={(event) => { if (event.target === event.currentTarget) event.currentTarget.close() }}
    >
      <div>
        <button type="button" className="dish-close" onClick={() => ref.current?.close()} aria-label={vi ? 'Đóng' : 'Close'}><X size={22} /></button>
        <h2>{dish.name}</h2>
        <p className="dish-sub">{dish.englishName}, {dish.portion}</p>
        <p className="dish-price">{dish.priceRangeVnd}{dish.vegFriendly && (vi ? ', có bản chay' : ', vegetarian option')}{dish.spice > 0 && (vi ? `, cay ${dish.spice}/3` : `, spice ${dish.spice}/3`)}</p>

        <h3>{isExact ? (vi ? `Quán có ${dish.name.toLowerCase()} (${matched.exact.length})` : `Places serving it (${matched.exact.length})`) : (vi ? 'Quán ăn gợi ý' : 'Suggested places')}</h3>
        {!isExact && !loadingPois && shown.length > 0 && <p className="dish-sub">{vi ? 'Chưa có quán nào ghi rõ món này, đây là các quán cùng nhóm.' : 'No place lists this dish by name yet. These are in the same category.'}</p>}
        {loadingPois ? <div className="nx-skeleton" role="status" aria-label={vi ? 'Đang tải' : 'Loading'} /> : shown.length === 0 ? (
          <p>{vi ? 'Chưa có quán phù hợp trong danh mục.' : 'Nothing in the catalogue matches yet.'}</p>
        ) : (
          <ul className="dish-places">
            {shown.map((poi) => (
              <li key={poi.id}>
                <Link to={`/places/${poi.id}`}>{poi.name}</Link>
                <span>{poi.address || areaLabel(poi.district) || 'TP. Hồ Chí Minh'}{poi.opening_hours && `, ${poi.opening_hours}`}</span>
                <Link to={`/directions?dest=${encodeURIComponent(poi.id)}`} aria-label={vi ? `Chỉ đường tới ${poi.name}` : `Directions to ${poi.name}`}><Navigation size={18} aria-hidden="true" /></Link>
              </li>
            ))}
          </ul>
        )}
        <div className="action-row">
          <Link to={`/places?q=${encodeURIComponent(dish.poiKeywords[0] || dish.name)}`} className="btn-line">{vi ? 'Tìm trong Địa điểm' : 'Search all places'}</Link>
        </div>

        <h3>{vi ? 'Thành phần' : 'Ingredients'}</h3>
        <dl className="dish-layers">
          {dish.layers.map((layer) => (
            <div key={layer.id}>
              <dt>{vi ? layer.label : layer.englishLabel}</dt>
              <dd>{layer.detail} {layer.composition} {layer.preparation} {layer.flavorNote}</dd>
            </div>
          ))}
        </dl>
        <DishNotes dish={dish} />
      </div>
    </dialog>
  )
}
