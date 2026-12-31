import type * as THREE from 'three'
import { WebGLRenderer } from 'three'

// Check the canvas we actually render into, without reserving an extra GPU context.
export function createRenderer(canvas: HTMLCanvasElement, alpha = false): WebGLRenderer | null {
  const options = { alpha, antialias: true, powerPreference: 'high-performance' } as const
  try {
    const context = canvas.getContext('webgl2', options) as WebGL2RenderingContext | null
    return context ? new WebGLRenderer({ canvas, context, ...options }) : null
  } catch {
    // A browser may deny a context or lose GPU access during initialization.
    return null
  }
}

export function disposeObject3D(root: THREE.Object3D) {
  root.traverse((node) => {
    if ((node as THREE.Mesh).isMesh) {
      const mesh = node as THREE.Mesh
      mesh.geometry?.dispose()
      const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material]
      for (const mat of materials) {
        if (!mat) continue
        for (const value of Object.values(mat)) {
          if (value && typeof (value as THREE.Texture).dispose === 'function' && (value as THREE.Texture).isTexture) {
            ;(value as THREE.Texture).dispose()
          }
        }
        mat.dispose()
      }
    }
  })
}
