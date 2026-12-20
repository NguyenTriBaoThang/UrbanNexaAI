import {
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type MouseEvent,
  type ReactNode,
} from 'react'

export interface TiltCard3DProps {
  children: ReactNode
  className?: string
  maxTilt?: number
  scale?: number
  glare?: boolean
  perspective?: number
  elevation?: 'subtle' | 'postcard' | 'dramatic'
  onClick?: () => void
  style?: CSSProperties
}

export function TiltCard3D({
  children,
  className = '',
  maxTilt = 6,
  scale = 1.015,
  glare = true,
  perspective = 1100,
  elevation = 'postcard',
  onClick,
  style,
}: TiltCard3DProps) {
  const cardRef = useRef<HTMLDivElement>(null)
  const rafRef = useRef<number | null>(null)
  const [reducedMotion, setReducedMotion] = useState(false)
  const [isHovered, setIsHovered] = useState(false)

  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return
    const mq = window.matchMedia('(prefers-reduced-motion: reduce), (hover: none)')
    const sync = () => setReducedMotion(mq.matches)
    sync()
    mq.addEventListener?.('change', sync)
    return () => {
      mq.removeEventListener?.('change', sync)
      if (rafRef.current !== null) {
        cancelAnimationFrame(rafRef.current)
      }
    }
  }, [])

  const applyTilt = (tiltX: number, tiltY: number, pctX: number, pctY: number, active: boolean) => {
    const el = cardRef.current
    if (!el) return
    el.style.setProperty('--rx', `${tiltX.toFixed(2)}deg`)
    el.style.setProperty('--ry', `${tiltY.toFixed(2)}deg`)
    el.style.setProperty('--gx', `${pctX.toFixed(1)}%`)
    el.style.setProperty('--gy', `${pctY.toFixed(1)}%`)
    el.style.setProperty('--tilt-scale', active ? String(scale) : '1')
    el.style.setProperty('--glare-opacity', active && glare ? '0.18' : '0')
  }

  const handleMouseMove = (e: MouseEvent<HTMLDivElement>) => {
    if (reducedMotion || !cardRef.current) return
    const clientX = e.clientX
    const clientY = e.clientY

    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current)
    }

    rafRef.current = requestAnimationFrame(() => {
      const el = cardRef.current
      if (!el) return
      const rect = el.getBoundingClientRect()
      if (rect.width <= 0 || rect.height <= 0) return

      const x = clientX - rect.left
      const y = clientY - rect.top
      const normX = Math.max(-1, Math.min(1, (x - rect.width / 2) / (rect.width / 2)))
      const normY = Math.max(-1, Math.min(1, (y - rect.height / 2) / (rect.height / 2)))

      const tiltX = -normY * maxTilt
      const tiltY = normX * maxTilt
      const pctX = Math.max(0, Math.min(100, (x / rect.width) * 100))
      const pctY = Math.max(0, Math.min(100, (y / rect.height) * 100))

      applyTilt(tiltX, tiltY, pctX, pctY, true)
    })
  }

  const handleMouseEnter = () => {
    if (reducedMotion) return
    setIsHovered(true)
  }

  const handleMouseLeave = () => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current)
      rafRef.current = null
    }
    setIsHovered(false)
    applyTilt(0, 0, 50, 50, false)
  }

  return (
    <div
      ref={cardRef}
      className={`tilt-card-3d tilt-elevation-${elevation} ${isHovered ? 'is-tilting' : ''} ${className}`.trim()}
      onMouseMove={handleMouseMove}
      onMouseEnter={handleMouseEnter}
      onMouseLeave={handleMouseLeave}
      onClick={onClick}
      style={
        {
          '--tilt-perspective': `${perspective}px`,
          '--rx': '0deg',
          '--ry': '0deg',
          '--gx': '50%',
          '--gy': '50%',
          '--tilt-scale': '1',
          '--glare-opacity': '0',
          ...style,
        } as CSSProperties
      }
    >
      {children}
      {glare && !reducedMotion && <div className="tilt-glare" aria-hidden="true" />}
    </div>
  )
}
