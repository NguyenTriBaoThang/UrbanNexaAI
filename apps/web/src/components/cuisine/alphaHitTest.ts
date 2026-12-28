/**
 * Pixel-perfect RGBA alpha hit-testing for stacked 2D transparent PNG layers.
 * Each PNG is rasterized once onto a lightweight offscreen mask (336x189) so hover & click
 * hit-testing runs in O(layers) microseconds with zero DOM hit-box overlap bugs.
 */

export interface AlphaMask {
  width: number
  height: number
  naturalWidth: number
  naturalHeight: number
  alpha: Uint8Array
}

export interface LayerTransformState {
  id: string
  zIndex: number
  /** Transform origin in % of stage box (0..100). */
  originXPct: number
  originYPct: number
  /** Current translation in px inside the stage box. */
  txPx: number
  tyPx: number
  /** Uniform scale applied around (originXPct, originYPct). */
  scale: number
  /** Rotation in degrees applied around (originXPct, originYPct). */
  rotateDeg: number
  /** Current opacity 0..1 (layers below 0.12 are ignored for picking). */
  opacity: number
}

const MASK_MAX_WIDTH = 336
const maskCache = new Map<string, Promise<AlphaMask | null>>()

export function loadAlphaMask(src: string): Promise<AlphaMask | null> {
  const existing = maskCache.get(src)
  if (existing) return existing

  const promise = new Promise<AlphaMask | null>((resolve) => {
    const img = new Image()
    img.crossOrigin = 'anonymous'
    img.onload = () => {
      try {
        const nw = img.naturalWidth || 1
        const nh = img.naturalHeight || 1
        const ratio = Math.min(1, MASK_MAX_WIDTH / nw)
        const mw = Math.max(1, Math.round(nw * ratio))
        const mh = Math.max(1, Math.round(nh * ratio))
        const canvas = document.createElement('canvas')
        canvas.width = mw
        canvas.height = mh
        const ctx = canvas.getContext('2d', { willReadFrequently: true })
        if (!ctx) {
          resolve(null)
          return
        }
        ctx.clearRect(0, 0, mw, mh)
        ctx.drawImage(img, 0, 0, mw, mh)
        const pixels = ctx.getImageData(0, 0, mw, mh).data
        const alpha = new Uint8Array(mw * mh)
        for (let i = 0; i < alpha.length; i++) {
          alpha[i] = pixels[i * 4 + 3]
        }
        resolve({ width: mw, height: mh, naturalWidth: nw, naturalHeight: nh, alpha })
      } catch {
        resolve(null)
      }
    }
    img.onerror = () => resolve(null)
    img.src = src
  })

  maskCache.set(src, promise)
  return promise
}

/**
 * Inverse-maps a stage-local pointer coordinate (px, py) through each layer's exact CSS transform
 * (`translate3d(txPx, tyPx, 0) rotate(rotateDeg) scale(scale)` around `originXPct, originYPct`)
 * and `object-fit: contain` box, then checks the layer's cached alpha mask from top z-index down.
 */
export function hitTestAlphaLayers(
  px: number,
  py: number,
  stageW: number,
  stageH: number,
  layers: LayerTransformState[],
  masks: Map<string, AlphaMask>,
  alphaThreshold = 26,
): string | null {
  if (stageW <= 0 || stageH <= 0) return null

  const sorted = [...layers].sort((a, b) => b.zIndex - a.zIndex)

  for (const layer of sorted) {
    if (layer.opacity < 0.14 || layer.scale <= 0.01) continue
    const mask = masks.get(layer.id)
    if (!mask) continue

    const ox = (layer.originXPct / 100) * stageW
    const oy = (layer.originYPct / 100) * stageH

    // Inverse of CSS `translate(tx, ty) rotate(rad) scale(s)` about (ox, oy):
    // 1. Undo origin offset + translation
    const dx = px - ox - layer.txPx
    const dy = py - oy - layer.tyPx

    // 2. Undo rotation
    let rx = dx
    let ry = dy
    if (Math.abs(layer.rotateDeg) > 0.01) {
      const rad = (-layer.rotateDeg * Math.PI) / 180
      const cos = Math.cos(rad)
      const sin = Math.sin(rad)
      rx = dx * cos - dy * sin
      ry = dx * sin + dy * cos
    }

    // 3. Undo scale and restore origin
    const localX = rx / layer.scale + ox
    const localY = ry / layer.scale + oy

    if (localX < 0 || localX > stageW || localY < 0 || localY > stageH) continue

    // 4. Account for `object-fit: contain` inside stageW x stageH
    const imgAspect = mask.naturalWidth / mask.naturalHeight
    const stageAspect = stageW / stageH
    let drawW = stageW
    let drawH = stageH
    let offsetX = 0
    let offsetY = 0
    if (stageAspect > imgAspect) {
      drawH = stageH
      drawW = stageH * imgAspect
      offsetX = (stageW - drawW) / 2
    } else {
      drawW = stageW
      drawH = stageW / imgAspect
      offsetY = (stageH - drawH) / 2
    }

    const u = (localX - offsetX) / drawW
    const v = (localY - offsetY) / drawH
    if (u < 0 || u >= 1 || v < 0 || v >= 1) continue

    const mx = Math.min(mask.width - 1, Math.max(0, Math.floor(u * mask.width)))
    const my = Math.min(mask.height - 1, Math.max(0, Math.floor(v * mask.height)))

    // Sample a tiny 3x3 cross so thin edges (chives, noodles, chili) are effortless to pick
    let hit = false
    for (const [oxs, oys] of [
      [0, 0],
      [-1, 0],
      [1, 0],
      [0, -1],
      [0, 1],
    ]) {
      const sx = Math.min(mask.width - 1, Math.max(0, mx + oxs))
      const sy = Math.min(mask.height - 1, Math.max(0, my + oys))
      if (mask.alpha[sy * mask.width + sx] >= alphaThreshold) {
        hit = true
        break
      }
    }
    if (hit) return layer.id
  }

  return null
}
