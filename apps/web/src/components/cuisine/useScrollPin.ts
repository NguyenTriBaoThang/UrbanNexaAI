import { useCallback, useEffect, useState, type RefObject } from 'react'

export interface ScrollPinState {
  /** Normalized scroll progress through the runway, clamped to [0, 1]. */
  progress: number
  /** Smooth 0..1 explode amount (0 = assembled dish, 1 = fully separated layers). */
  explodeFactor: number
  /** -1 = assembled hero view; 0..(layerCount - 1) = active ingredient act. */
  activeAct: number
  /** True when user prefers reduced motion. */
  reducedMotion: boolean
  /** True on narrow screens where tall sticky runways should collapse to compact click mode. */
  isCompactViewport: boolean
  /** Smoothly scrolls the runway to a normalized progress value in [0, 1]. */
  jumpToProgress: (targetProgress: number) => void
}

function clamp01(v: number): number {
  return v <= 0 ? 0 : v >= 1 ? 1 : v
}

function smoothstep(edge0: number, edge1: number, x: number): number {
  const t = clamp01((x - edge0) / Math.max(0.0001, edge1 - edge0))
  return t * t * (3 - 2 * t)
}

/**
 * Lightweight 60fps sticky-runway progress tracker inspired by scroll-animation-skill's
 * `<motion-pin>` and open-3d-skills' `scroll-film` (single rAF-coalesced passive scroll listener,
 * zero external dependencies, full `prefers-reduced-motion` support).
 */
export function useScrollPin(
  runwayRef: RefObject<HTMLElement | null>,
  layerCount: number,
  enabled: boolean,
): ScrollPinState {
  const [reducedMotion, setReducedMotion] = useState(() =>
    typeof window !== 'undefined' ? window.matchMedia('(prefers-reduced-motion: reduce)').matches : false,
  )
  const [isCompactViewport, setIsCompactViewport] = useState(() =>
    typeof window !== 'undefined' ? window.matchMedia('(max-width: 960px)').matches : false,
  )
  const [progress, setProgress] = useState(0)

  useEffect(() => {
    if (typeof window === 'undefined') return
    const mqMotion = window.matchMedia('(prefers-reduced-motion: reduce)')
    const mqCompact = window.matchMedia('(max-width: 960px)')
    const onMotion = () => setReducedMotion(mqMotion.matches)
    const onCompact = () => setIsCompactViewport(mqCompact.matches)
    onMotion()
    onCompact()
    mqMotion.addEventListener('change', onMotion)
    mqCompact.addEventListener('change', onCompact)
    return () => {
      mqMotion.removeEventListener('change', onMotion)
      mqCompact.removeEventListener('change', onCompact)
    }
  }, [])

  const active = enabled && !reducedMotion && !isCompactViewport

  useEffect(() => {
    if (!active) {
      setProgress(0)
      return
    }
    let rafId = 0

    const measure = () => {
      rafId = 0
      const el = runwayRef.current
      if (!el) return
      const rect = el.getBoundingClientRect()
      const headerOffset = 78
      const scrollable = Math.max(1, el.offsetHeight - window.innerHeight + headerOffset)
      const next = clamp01((headerOffset - rect.top) / scrollable)
      setProgress((prev) => (Math.abs(prev - next) < 0.0015 ? prev : next))
    }

    const schedule = () => {
      if (!rafId) rafId = window.requestAnimationFrame(measure)
    }

    measure()
    window.addEventListener('scroll', schedule, { passive: true })
    window.addEventListener('resize', schedule, { passive: true })
    return () => {
      if (rafId) window.cancelAnimationFrame(rafId)
      window.removeEventListener('scroll', schedule)
      window.removeEventListener('resize', schedule)
    }
  }, [active, runwayRef])

  const jumpToProgress = useCallback(
    (targetProgress: number) => {
      const el = runwayRef.current
      if (!el) return
      const headerOffset = 78
      const scrollable = Math.max(1, el.offsetHeight - window.innerHeight + headerOffset)
      const elTop = el.getBoundingClientRect().top + window.scrollY
      const targetY = elTop - headerOffset + clamp01(targetProgress) * scrollable
      window.scrollTo({ top: targetY, behavior: reducedMotion ? 'auto' : 'smooth' })
    },
    [runwayRef, reducedMotion],
  )

  const explodeFactor = smoothstep(0.08, 0.28, progress)

  let activeAct = -1
  if (layerCount > 0 && progress >= 0.24) {
    const actSpan = (progress - 0.24) / 0.76
    activeAct = Math.min(layerCount - 1, Math.max(0, Math.floor(actSpan * layerCount)))
  }

  return {
    progress,
    explodeFactor,
    activeAct,
    reducedMotion,
    isCompactViewport,
    jumpToProgress,
  }
}
