import { useEffect, useMemo, useRef, useState, type CSSProperties, type MouseEvent } from 'react'
import type { DishIngredientLayer } from '../../data/vietnameseCuisine'
import {
  hitTestAlphaLayers,
  loadAlphaMask,
  type AlphaMask,
  type LayerTransformState,
} from './alphaHitTest'
import { DISH_PHYSICAL_CONFIGS } from './physicalAssembly'

interface ExplodedDishArtworkProps {
  dishId: string
  dishName?: string
  assembledImage?: string
  layers: DishIngredientLayer[]
  /** Continuous explode progress 0..1 (overrides boolean `expanded` when provided). */
  explodeProgress?: number
  /** Backward-compatible boolean toggle (0 or 1). */
  expanded?: boolean
  activeLayerId: string | null
  locale?: 'vi' | 'en'
  showLeaderLines?: boolean
  /** If true on a physically calibrated dish, skip blending to the assembled JPG at p=0 (100% pure PNG stack). */
  purePngOnly?: boolean
  onToggleExpand: () => void
  onSelectLayer: (layerId: string) => void
}

function clamp01(v: number): number {
  return v <= 0 ? 0 : v >= 1 ? 1 : v
}

function smoothstep(edge0: number, edge1: number, x: number): number {
  const t = clamp01((x - edge0) / Math.max(0.0001, edge1 - edge0))
  return t * t * (3 - 2 * t)
}

function easeOutCubic(t: number): number {
  const u = 1 - clamp01(t)
  return 1 - u * u * u
}

/**
 * Interactive 2.5D Exploded Dish Viewer with:
 * 1. Critically-damped rAF spring follower for velvety physical separation & reassembly.
 * 2. Physically calibrated per-layer assembly transforms (e.g. Pho Bo's 5 PNG layers fly
 *    directly into and out of the exact porcelain bowl coordinates with zero hollow crossfade).
 * 3. Pixel-perfect offscreen Canvas Alpha Hit-Testing so users can hover and click directly
 *    on the actual 2D food pixels (beef, noodles, herbs, spices, bowl) — even with labels hidden!
 */
export function ExplodedDishArtwork({
  dishId,
  dishName,
  assembledImage,
  layers,
  explodeProgress,
  expanded = false,
  activeLayerId,
  locale = 'vi',
  showLeaderLines = true,
  purePngOnly = false,
  onToggleExpand,
  onSelectLayer,
}: ExplodedDishArtworkProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const masksRef = useRef<Map<string, AlphaMask>>(new Map())

  const targetP = clamp01(explodeProgress !== undefined ? explodeProgress : expanded ? 1 : 0)
  const targetPRef = useRef(targetP)
  targetPRef.current = targetP

  // Critically-damped spring progress for natural physical motion on click, drag, or scroll
  const [springP, setSpringP] = useState(targetP)
  const springPosRef = useRef(targetP)
  const springVelRef = useRef(0)

  const [stageSize, setStageSize] = useState<{ w: number; h: number }>({ w: 800, h: 450 })
  const [tilt, setTilt] = useState<{ x: number; y: number }>({ x: 0, y: 0 })
  const [hoveredLayerId, setHoveredLayerId] = useState<string | null>(null)
  const [cursorPos, setCursorPos] = useState<{ x: number; y: number } | null>(null)

  const physicalCfg = DISH_PHYSICAL_CONFIGS[dishId] ?? null
  const vi = locale === 'vi'

  // Observe container dimensions for accurate pixel-space transforms & hit-testing
  useEffect(() => {
    const el = containerRef.current
    if (!el) return
    const update = () => {
      setStageSize({ w: el.clientWidth || 800, h: el.clientHeight || 450 })
    }
    update()
    const obs = new ResizeObserver(update)
    obs.observe(el)
    return () => obs.disconnect()
  }, [])

  // Preload lightweight RGBA alpha masks for every layer PNG once
  useEffect(() => {
    let active = true
    const map = new Map<string, AlphaMask>()
    Promise.all(
      layers.map(async (layer) => {
        const mask = await loadAlphaMask(`/images/cuisine/layers/${dishId}/${layer.id}.png?v=2`)
        if (mask) map.set(layer.id, mask)
      }),
    ).then(() => {
      if (active) masksRef.current = map
    })
    return () => {
      active = false
    }
  }, [dishId, layers])

  // Damped spring loop toward targetP
  useEffect(() => {
    let rafId = 0
    let lastTime = performance.now()
    const stiffness = 150
    const damping = 22

    const tick = (now: number) => {
      const dt = Math.min(0.04, Math.max(0.001, (now - lastTime) / 1000))
      lastTime = now

      const target = targetPRef.current
      const pos = springPosRef.current
      const vel = springVelRef.current
      const force = (target - pos) * stiffness
      const nextVel = (vel + force * dt) * Math.max(0, 1 - damping * dt)
      let nextPos = pos + nextVel * dt

      if (Math.abs(target - nextPos) < 0.0012 && Math.abs(nextVel) < 0.002) {
        nextPos = target
        springPosRef.current = nextPos
        springVelRef.current = 0
        setSpringP(nextPos)
        return
      }

      nextPos = clamp01(nextPos)
      springPosRef.current = nextPos
      springVelRef.current = nextVel
      setSpringP(nextPos)
      rafId = requestAnimationFrame(tick)
    }

    rafId = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(rafId)
  }, [targetP])

  const p = springP
  const count = layers.length
  const mid = (count - 1) / 2
  const isInteractiveLayers = physicalCfg ? (purePngOnly ? true : p > 0.14) : p > 0.16
  const pinsVisible = p >= 0.72

  // Compute exact per-layer pixel transforms (shared between CSS render AND pixel-perfect hit-tester!)
  const computedLayers = useMemo(() => {
    const focusId = hoveredLayerId ?? (pinsVisible ? activeLayerId : null)

    return layers.map((layer, idx) => {
      const isHovered = hoveredLayerId === layer.id
      const isSelected = activeLayerId === layer.id
      const isFocused = focusId === layer.id
      const isDimmed = (pinsVisible || hoveredLayerId !== null) && focusId !== null && !isFocused

      const pose = physicalCfg?.layers[layer.id]
      let originXPct = 50
      let originYPct = 50
      let txPx = 0
      let tyPx = 0
      let scale = 1
      let rotateDeg = 0
      let opacity = 1

      if (pose && physicalCfg) {
        // Physically calibrated assembly <-> exploded stack
        originXPct = pose.cxPct
        originYPct = pose.cyPct

        const [w0, w1] = pose.travelWindow
        const localT = easeOutCubic((p - w0) / Math.max(0.001, w1 - w0))
        const collapse = 1 - localT

        const txPct = pose.assembledTxPct * collapse
        const tyPct = pose.assembledTyPct * collapse + (pose.explodedTyPct ?? 0) * localT
        scale = pose.assembledScale * collapse + 1.0 * localT
        rotateDeg = pose.assembledRotateDeg * collapse

        // Subtle 2.5D mouse parallax + hover/active micro-lift
        const depthFactor = 1.2 + (count - idx) * 0.35
        const parallaxX = p > 0.12 ? tilt.x * depthFactor * 2.4 * p : 0
        const parallaxY = p > 0.12 ? tilt.y * depthFactor * 1.5 * p : 0
        const liftPx = isHovered ? -9 : pinsVisible && isSelected ? -6 : 0
        const hoverScale = isHovered ? 1.055 : pinsVisible && isSelected ? 1.035 : 1.0

        txPx = (txPct / 100) * stageSize.w + parallaxX
        tyPx = (tyPct / 100) * stageSize.h + parallaxY + liftPx
        scale *= hoverScale

        if (purePngOnly) {
          opacity = isDimmed ? 0.38 : 1
        } else {
          const [f0, f1] = physicalCfg.layersFadeInWindow
          const reveal = smoothstep(f0, f1, p)
          opacity = reveal * (isDimmed ? 0.36 : 1)
        }
      } else {
        // Default smooth 2.5D vertical separation for other dishes
        const rel = idx - mid
        const baseY = -rel * 28 * (1 - p) + rel * 8 * p
        const liftPx = isHovered ? -9 : pinsVisible && isSelected ? -6 : 0
        const depthFactor = 1.4 + (count - idx) * 0.45
        txPx = p > 0.12 ? tilt.x * depthFactor * 2.8 * p : 0
        tyPx = baseY + liftPx + (p > 0.12 ? tilt.y * depthFactor * 1.8 * p : 0)
        scale = (0.88 + 0.12 * p) * (isHovered ? 1.055 : pinsVisible && isSelected ? 1.04 : 1)
        const layerReveal = clamp01((p - (0.06 + idx * 0.045)) / 0.36)
        opacity = layerReveal * (isDimmed ? 0.34 : 1)
      }

      // Preserve authentic depth order during physical assembly (so noodles never jump in front of beef/bowl!)
      const allowRaiseZ = p > 0.48
      const zIndex = (isHovered || (pinsVisible && isSelected)) && allowRaiseZ ? 20 : 12 - idx

      const hitState: LayerTransformState = {
        id: layer.id,
        zIndex,
        originXPct,
        originYPct,
        txPx,
        tyPx,
        scale,
        rotateDeg,
        opacity,
      }

      return { layer, idx, isHovered, isSelected, isFocused, hitState }
    })
  }, [
    layers,
    count,
    mid,
    physicalCfg,
    purePngOnly,
    p,
    stageSize.w,
    stageSize.h,
    tilt.x,
    tilt.y,
    hoveredLayerId,
    activeLayerId,
    pinsVisible,
  ])

  // Assembled hero photo opacity & backdrop opacity
  const assembledOpacity = useMemo(() => {
    if (!assembledImage) return 0
    if (physicalCfg) {
      if (purePngOnly) return 0
      const [b0, b1] = physicalCfg.assembledBlendWindow
      return 1 - smoothstep(b0, b1, p)
    }
    return clamp01(1 - p / 0.62)
  }, [assembledImage, physicalCfg, purePngOnly, p])

  const backdropOpacity = useMemo(() => {
    if (physicalCfg) {
      return purePngOnly ? 1 : smoothstep(0.0, 0.08, p)
    }
    return clamp01((p - 0.08) / 0.52)
  }, [physicalCfg, purePngOnly, p])

  const hitStates = useMemo(() => computedLayers.map((c) => c.hitState), [computedLayers])

  const handleMouseMove = (e: MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect()
    const px = e.clientX - rect.left
    const py = e.clientY - rect.top
    const nx = (px / Math.max(1, rect.width)) * 2 - 1
    const ny = (py / Math.max(1, rect.height)) * 2 - 1
    setTilt({ x: nx, y: ny })

    if (!isInteractiveLayers) {
      if (hoveredLayerId !== null) setHoveredLayerId(null)
      if (cursorPos !== null) setCursorPos(null)
      return
    }

    const hitId = hitTestAlphaLayers(px, py, rect.width, rect.height, hitStates, masksRef.current)
    setHoveredLayerId(hitId)
    setCursorPos(hitId ? { x: px, y: py } : null)
  }

  const handleMouseLeave = () => {
    if (tilt.x !== 0 || tilt.y !== 0) setTilt({ x: 0, y: 0 })
    if (hoveredLayerId !== null) setHoveredLayerId(null)
    if (cursorPos !== null) setCursorPos(null)
  }

  const handleStageClick = (e: MouseEvent<HTMLDivElement>) => {
    if (!isInteractiveLayers) {
      onToggleExpand()
      return
    }
    const rect = e.currentTarget.getBoundingClientRect()
    const px = e.clientX - rect.left
    const py = e.clientY - rect.top
    const hitId = hitTestAlphaLayers(px, py, rect.width, rect.height, hitStates, masksRef.current)
    if (hitId) {
      onSelectLayer(hitId)
    }
  }

  const hoveredLayer = hoveredLayerId ? layers.find((l) => l.id === hoveredLayerId) ?? null : null
  const stageCursor = !isInteractiveLayers ? 'cursor-pointer' : hoveredLayerId ? 'cursor-pointer' : 'cursor-default'

  return (
    <div
      ref={containerRef}
      className={`exploded-artwork relative h-full w-full overflow-hidden select-none ${stageCursor} ${
        isInteractiveLayers ? 'is-separated' : 'group'
      }`}
      onClick={handleStageClick}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      role={!isInteractiveLayers ? 'button' : undefined}
      tabIndex={!isInteractiveLayers ? 0 : undefined}
      aria-label={
        !isInteractiveLayers
          ? vi
            ? `Bấm vào món ${dishName || dishId} để tách lớp và xem chi tiết thành phần`
            : `Tap ${dishName || dishId} to pull apart its ingredient layers`
          : undefined
      }
      onKeyDown={
        !isInteractiveLayers
          ? (e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault()
                onToggleExpand()
              }
            }
          : undefined
      }
    >
      {/* 1. Studio Backdrop (layers/<dish>/bg.png) */}
      <img
        src={`/images/cuisine/layers/${dishId}/bg.png?v=2`}
        alt=""
        aria-hidden="true"
        draggable={false}
        className="pointer-events-none absolute inset-0 h-full w-full object-cover"
        style={{
          opacity: backdropOpacity,
          transform: `scale(${(1.03 - p * 0.03).toFixed(3)}) translate3d(${(-tilt.x * 3.5 * p).toFixed(1)}px, ${(-tilt.y * 2.5 * p).toFixed(1)}px, 0)`,
        }}
      />

      {/* 2. Individual Transparent RGBA Ingredient Layers (Pixel-Perfect Hover & Clickable!) */}
      {computedLayers.map(({ layer, isHovered, isSelected, hitState }) => {
        const transformStr = `translate3d(${hitState.txPx.toFixed(1)}px, ${hitState.tyPx.toFixed(1)}px, 0) rotate(${hitState.rotateDeg.toFixed(2)}deg) scale(${hitState.scale.toFixed(3)})`

        const layerStyle: CSSProperties = {
          opacity: hitState.opacity,
          transformOrigin: `${hitState.originXPct}% ${hitState.originYPct}%`,
          transform: transformStr,
          filter: isHovered
            ? 'brightness(1.09) saturate(1.08) drop-shadow(0 0 12px rgba(255, 226, 150, 0.85)) drop-shadow(0 20px 26px rgba(0,0,0,0.48))'
            : pinsVisible && isSelected
              ? 'brightness(1.06) saturate(1.05) drop-shadow(0 22px 30px rgba(0,0,0,0.5))'
              : 'drop-shadow(0 10px 18px rgba(0,0,0,0.28))',
          transition: 'filter 180ms ease, opacity 200ms ease',
          zIndex: hitState.zIndex,
          willChange: 'transform, opacity',
        }

        return (
          <img
            key={layer.id}
            src={`/images/cuisine/layers/${dishId}/${layer.id}.png?v=2`}
            alt={`${dishName || dishId}: ${layer.label}`}
            loading="lazy"
            draggable={false}
            className="pointer-events-none absolute inset-0 h-full w-full object-contain"
            style={layerStyle}
          />
        )
      })}

      {/* 3. Animated SVG Leader Lines + Anchor Dots + Interactive Street-Sign Plate Pins */}
      {showLeaderLines && pinsVisible && (
        <>
          <svg className="dish-leaders" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
            {layers.map((layer) => {
              const active = layer.id === (hoveredLayerId ?? activeLayerId)
              const midX = (layer.x + layer.targetX) / 2
              return (
                <g key={layer.id} className={active ? 'is-active' : 'is-idle'}>
                  <path
                    className={active ? 'is-active' : ''}
                    d={`M ${layer.x} ${layer.y} H ${midX} L ${layer.targetX} ${layer.targetY}`}
                  />
                  <circle
                    cx={layer.targetX}
                    cy={layer.targetY}
                    r={active ? 1.15 : 0.65}
                    className={active ? 'leader-dot is-active' : 'leader-dot'}
                  />
                </g>
              )
            })}
          </svg>
          {layers.map((layer, idx) => {
            const active = layer.id === (hoveredLayerId ?? activeLayerId)
            return (
              <button
                key={layer.id}
                type="button"
                className={`plate dish-pin ${active ? 'is-active' : ''}`}
                style={{ left: `${layer.x}%`, top: `${layer.y}%` }}
                aria-pressed={layer.id === activeLayerId}
                onMouseEnter={() => setHoveredLayerId(layer.id)}
                onMouseLeave={() => setHoveredLayerId(null)}
                onClick={(e) => {
                  e.stopPropagation()
                  onSelectLayer(layer.id)
                }}
              >
                <span className="dish-pin-num">0{idx + 1}</span>
                <span>{vi ? layer.label : layer.englishLabel}</span>
              </button>
            )
          })}
        </>
      )}

      {/* 4. Direct Pixel-Pick Hover Tooltip (follows pointer over the exact 2D food piece!) */}
      {hoveredLayer && cursorPos && isInteractiveLayers && (
        <div
          className="dish-hover-tag"
          style={{
            left: `${Math.min(stageSize.w - 190, Math.max(12, cursorPos.x + 14))}px`,
            top: `${Math.max(12, cursorPos.y - 38)}px`,
          }}
          aria-hidden="true"
        >
          <strong>{vi ? hoveredLayer.label : hoveredLayer.englishLabel}</strong>
          <span>{vi ? 'Click để soi chi tiết' : 'Click to inspect'}</span>
        </div>
      )}

      {/* 5. Unified Assembled Studio Dish Photo (aligns pixel-for-pixel with landed bowl on physical dishes) */}
      {assembledImage && assembledOpacity > 0.005 && (
        <div
          className="pointer-events-none absolute inset-0"
          style={{
            opacity: assembledOpacity,
            transform: physicalCfg?.matchExactFrame
              ? `scale(${(1 + p * 0.025).toFixed(3)})`
              : `scale(${(1 + p * 0.07).toFixed(3)})`,
            zIndex: 25,
            willChange: 'transform, opacity',
          }}
        >
          <img
            src={assembledImage}
            alt={dishName || dishId}
            loading="lazy"
            draggable={false}
            className={physicalCfg?.matchExactFrame ? 'dish-photo-exact' : 'dish-photo'}
          />
        </div>
      )}
    </div>
  )
}
