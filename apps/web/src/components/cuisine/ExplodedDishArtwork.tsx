import type { CSSProperties } from 'react'
import type { DishIngredientLayer } from '../../data/vietnameseCuisine'

interface ExplodedDishArtworkProps {
  dishId: string
  dishName?: string
  assembledImage?: string
  layers: DishIngredientLayer[]
  /** false = assembled dish photo; true = separated transparent ingredient layers */
  expanded: boolean
  activeLayerId: string | null
  onToggleExpand: () => void
  onSelectLayer: (layerId: string) => void
}

/**
 * Click-to-explode dish viewer:
 * - Collapsed (expanded=false): shows the unified assembled dish photo. Clicking anywhere on the dish
 *   smoothly transitions into the exploded ingredient view.
 * - Expanded (expanded=true): reveals the studio backdrop (`bg.png`) and each individual transparent
 *   RGBA ingredient PNG (`layers/<dish>/<layer.id>.png`) floating apart with staggered spring motion
 *   and per-layer hover/click highlight.
 */
export function ExplodedDishArtwork({
  dishId,
  dishName,
  assembledImage,
  layers,
  expanded,
  activeLayerId,
  onToggleExpand,
  onSelectLayer,
}: ExplodedDishArtworkProps) {
  const count = layers.length
  const mid = (count - 1) / 2

  return (
    <div
      className={`relative h-full w-full overflow-hidden rounded-xl select-none ${
        expanded ? '' : 'group cursor-pointer'
      }`}
      onClick={!expanded ? onToggleExpand : undefined}
      role={!expanded ? 'button' : undefined}
      tabIndex={!expanded ? 0 : undefined}
      aria-label={
        !expanded
          ? `Bấm vào món ${dishName || dishId} để tách lớp và xem chi tiết thành phần`
          : undefined
      }
      onKeyDown={
        !expanded
          ? (e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault()
                onToggleExpand()
              }
            }
          : undefined
      }
    >
      {/* 1. Studio Exploded Backdrop (layers/<dish>/bg.png) */}
      <img
        src={`/images/cuisine/layers/${dishId}/bg.png?v=2`}
        alt=""
        aria-hidden="true"
        draggable={false}
        className="pointer-events-none absolute inset-0 h-full w-full object-cover transition-opacity duration-500"
        style={{ opacity: expanded ? 1 : 0 }}
      />

      {/* 2. Individual Transparent RGBA Ingredient Layers */}
      {layers.map((layer, idx) => {
        const isActive = activeLayerId === layer.id
        const isDimmed = expanded && activeLayerId !== null && !isActive
        // Pull inward toward center when collapsed; spread gently apart when expanded
        const rel = idx - mid
        const collapsedShiftY = -rel * 26
        const expandedShiftY = rel * 6
        const activeLift = expanded && isActive ? -6 : 0
        const ty = expanded ? expandedShiftY + activeLift : collapsedShiftY

        const layerStyle: CSSProperties = {
          opacity: expanded ? (isDimmed ? 0.34 : 1) : 0,
          transform: `translateY(${ty.toFixed(1)}px) scale(${expanded ? (isActive ? 1.045 : 1) : 0.9})`,
          filter:
            expanded && isActive
              ? 'brightness(1.06) drop-shadow(0 20px 28px rgba(0,0,0,0.48))'
              : 'drop-shadow(0 10px 16px rgba(0,0,0,0.28))',
          transition: `transform 520ms cubic-bezier(0.22, 1, 0.36, 1) ${expanded ? idx * 45 : 0}ms, opacity 420ms ease ${expanded ? idx * 35 : 0}ms, filter 220ms ease`,
          zIndex: isActive ? 20 : 12 - idx,
        }

        return (
          <img
            key={layer.id}
            src={`/images/cuisine/layers/${dishId}/${layer.id}.png?v=2`}
            alt={`${dishName || dishId} — ${layer.label}`}
            loading="lazy"
            draggable={false}
            onClick={(e) => {
              if (!expanded) return
              e.stopPropagation()
              onSelectLayer(layer.id)
            }}
            className="pointer-events-none absolute inset-0 h-full w-full object-contain"
            style={layerStyle}
          />
        )
      })}

      {/* 3. Unified Assembled Studio Dish Photo (Default View) */}
      {assembledImage && (
        <div
          className="absolute inset-0 transition-all duration-500 ease-out"
          style={{
            opacity: expanded ? 0 : 1,
            transform: expanded ? 'scale(1.06)' : 'scale(1)',
            pointerEvents: expanded ? 'none' : 'auto',
            zIndex: 25,
          }}
        >
          <img
            src={assembledImage}
            alt={dishName || dishId}
            loading="lazy"
            draggable={false}
            className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-[1.03]"
          />
          {/* Subtle click invitation badge */}
          <div className="pointer-events-none absolute inset-x-0 bottom-5 flex justify-center">
            <span className="inline-flex items-center gap-2 rounded-full border border-white/30 bg-[#102722]/85 px-4 py-2 text-xs font-bold text-[#fffefa] shadow-xl backdrop-blur-md transition-transform duration-300 group-hover:scale-105">
              <span className="h-2 w-2 animate-pulse rounded-full bg-[#efc687]" />
              Bấm vào món ăn để tách lớp & khám phá {layers.length} thành phần
            </span>
          </div>
        </div>
      )}
    </div>
  )
}
