import { useEffect, useRef } from 'react'
import { livingPhoto } from '../../../../packages/shared/src/livingPhoto'

/** Landmark 81 across the river at dusk. The water and the lights move; reduced motion keeps the photo. */
export function RiverView() {
  const canvas = useRef<HTMLCanvasElement>(null)
  useEffect(() => livingPhoto(canvas.current!, '/images/river.webp', { water: .71, lights: .9, focus: [.4, .6] }), [])
  return (
    <div className="living" aria-hidden="true">
      <img src="/images/river.webp" alt="" style={{ objectPosition: '40% 60%' }} />
      <canvas ref={canvas} />
    </div>
  )
}
