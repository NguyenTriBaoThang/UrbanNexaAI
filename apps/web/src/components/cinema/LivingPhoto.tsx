import { useEffect, useRef } from 'react'
import { livingPhoto, type LivingPhotoOptions } from '../../../../../packages/shared/src/livingPhoto'

/** A real photo with moving water, lights or rain. Reduced motion and old browsers keep the still photo. */
export function LivingPhoto({ src, alt = '', className = '', ...options }: LivingPhotoOptions & { src: string; alt?: string; className?: string }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const key = JSON.stringify(options)
  useEffect(() => livingPhoto(canvas.current!, src, JSON.parse(key)), [src, key])
  const [x, y] = options.focus ?? [.5, .5]
  return <div className={'living ' + className}>
    <img src={src} alt={alt} loading="lazy" style={{ objectPosition: `${x * 100}% ${y * 100}%` }} />
    <canvas ref={canvas} aria-hidden />
  </div>
}
