import { useEffect, useRef, useState } from 'react'
import * as THREE from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { restorePalaceTexture } from './landmark/palaceMaterial'

export interface WalkthroughViewpoint {
  id: string
  label: string
  position: [number, number, number]
  lookAt: [number, number, number]
}

export interface Walkthrough3DProps {
  url: string
  title: string
  onClose: () => void
  mode?: 'exterior' | 'interior'
  viewpoints?: WalkthroughViewpoint[]
  walkBounds?: { minX: number; maxX: number; minZ: number; maxZ: number; floorY?: number }
}

export function Walkthrough3D({
  url,
  title,
  onClose,
  mode = 'exterior',
  viewpoints,
  walkBounds,
}: Walkthrough3DProps) {
  const mount = useRef<HTMLDivElement>(null)
  const applyPresetRef = useRef<((preset: WalkthroughViewpoint) => void) | null>(null)
  const [progress, setProgress] = useState(0)
  const [error, setError] = useState('')
  const [activePresetId, setActivePresetId] = useState<string>(viewpoints?.[0]?.id ?? '')

  useEffect(() => {
    const host = mount.current
    if (!host) return
    let disposed = false
    let frame = 0
    const isInterior = mode === 'interior'

    const scene = new THREE.Scene()
    scene.background = new THREE.Color(isInterior ? 0x1a1614 : 0xcedbe4)
    if (isInterior) {
      scene.fog = new THREE.FogExp2(0x1f1916, 0.0045)
    }

    const camera = new THREE.PerspectiveCamera(isInterior ? 65 : 72, 1, 0.05, 2000)
    const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' })
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
    renderer.outputColorSpace = THREE.SRGBColorSpace
    if (isInterior) {
      renderer.toneMapping = THREE.ACESFilmicToneMapping
      renderer.toneMappingExposure = 1.15
    }
    host.appendChild(renderer.domElement)

    if (isInterior) {
      // Warm cathedral lighting so ivory vaults, stained glass, mosaic floor & Meshy statues shine
      scene.add(new THREE.HemisphereLight(0xfff5e4, 0x5c4a3d, 1.9))
      const mainLight = new THREE.DirectionalLight(0xfff1dc, 1.8)
      mainLight.position.set(12, 24, -10)
      scene.add(mainLight)
      const sanctuaryLight = new THREE.PointLight(0xffdfad, 65, 45, 1.5)
      sanctuaryLight.position.set(0, 10, -47)
      scene.add(sanctuaryLight)
      const naveLight = new THREE.PointLight(0xffe8c8, 45, 45, 1.5)
      naveLight.position.set(0, 12, -22)
      scene.add(naveLight)
    } else {
      scene.add(new THREE.HemisphereLight(0xffffff, 0x64748b, 2.3))
      const sun = new THREE.DirectionalLight(0xffffff, 2.5)
      sun.position.set(25, 60, 30)
      scene.add(sun)
    }

    let bounds = new THREE.Box3(new THREE.Vector3(-50, 0, -50), new THREE.Vector3(50, 20, 50))
    let eyeHeight = 1.75
    let speed = isInterior ? 6 : 5
    let ready = false
    let yaw = 0
    let pitch = 0
    let dragging = false
    let lastPointerX = 0
    let lastPointerY = 0
    const keys = new Set<string>()
    const clock = new THREE.Clock()

    const setCameraLookAt = (pos: [number, number, number], target: [number, number, number]) => {
      camera.position.set(pos[0], pos[1], pos[2])
      camera.lookAt(target[0], target[1], target[2])
      const dir = camera.getWorldDirection(new THREE.Vector3())
      yaw = Math.atan2(-dir.x, -dir.z)
      pitch = THREE.MathUtils.clamp(Math.asin(THREE.MathUtils.clamp(dir.y, -0.99, 0.99)), -1.35, 1.35)
      camera.rotation.set(pitch, yaw, 0, 'YXZ')
    }

    applyPresetRef.current = (preset: WalkthroughViewpoint) => {
      setCameraLookAt(preset.position, preset.lookAt)
      setActivePresetId(preset.id)
    }

    const resize = () => {
      const width = host.clientWidth || 1
      const height = host.clientHeight || 1
      camera.aspect = width / height
      camera.updateProjectionMatrix()
      renderer.setSize(width, height)
    }
    resize()
    const observer = new ResizeObserver(resize)
    observer.observe(host)

    const loader = new GLTFLoader()
    loader.load(
      url,
      ({ scene: model }) => {
        if (disposed) return
        if (!isInterior) {
          restorePalaceTexture(model)
        }
        const rawBox = new THREE.Box3().setFromObject(model)
        const size = rawBox.getSize(new THREE.Vector3())
        if (!Number.isFinite(size.y) || size.y <= 0) {
          setError('Mô hình không có kích thước hợp lệ.')
          return
        }

        if (isInterior) {
          // Keep real-world meter scale and authored coordinate origin for enclosed interiors
          scene.add(model)
          bounds = new THREE.Box3().setFromObject(model)
          eyeHeight = 1.75
          speed = 6
          if (viewpoints && viewpoints.length > 0) {
            setCameraLookAt(viewpoints[0].position, viewpoints[0].lookAt)
            setActivePresetId(viewpoints[0].id)
          } else {
            const center = bounds.getCenter(new THREE.Vector3())
            setCameraLookAt(
              [center.x, bounds.min.y + eyeHeight, bounds.max.z - Math.min(8, size.z * 0.15)],
              [center.x, bounds.min.y + eyeHeight + 1, bounds.min.z],
            )
          }
        } else {
          // Preserve the model's proportions while giving the palace a human-scale height.
          const scale = 20 / size.y
          const center = rawBox.getCenter(new THREE.Vector3())
          model.scale.setScalar(scale)
          model.position.set(-center.x * scale, -rawBox.min.y * scale, -center.z * scale)
          scene.add(model)
          bounds = new THREE.Box3().setFromObject(model)
          eyeHeight = Math.min(1.7, Math.max(0.5, bounds.max.y * 0.08))
          speed = Math.max(2, Math.min(8, bounds.getSize(new THREE.Vector3()).length() / 30))
          setCameraLookAt(
            [0, bounds.min.y + eyeHeight, bounds.max.z + Math.max(4, bounds.getSize(new THREE.Vector3()).z * 0.08)],
            [0, bounds.min.y + eyeHeight + 1, 0],
          )
        }
        ready = true
        setProgress(100)
      },
      (event) => {
        if (!disposed && event.total > 0) {
          setProgress(Math.min(99, Math.round((event.loaded / event.total) * 100)))
        }
      },
      () => {
        if (!disposed) setError('Không tải được file GLB. Kiểm tra đường dẫn hoặc tải lại trang.')
      },
    )

    const onKeyDown = (event: KeyboardEvent) => {
      if (['KeyW', 'KeyA', 'KeyS', 'KeyD', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'ShiftLeft', 'ShiftRight'].includes(event.code)) {
        event.preventDefault()
      }
      keys.add(event.code)
      if (event.code === 'Escape') {
        if (document.pointerLockElement === renderer.domElement) {
          document.exitPointerLock?.()
        } else {
          onClose()
        }
      }
    }
    const onKeyUp = (event: KeyboardEvent) => keys.delete(event.code)

    const onMouseMove = (event: MouseEvent) => {
      if (!ready) return
      if (document.pointerLockElement === renderer.domElement) {
        yaw -= event.movementX * 0.002
        pitch = THREE.MathUtils.clamp(pitch - event.movementY * 0.002, -1.35, 1.35)
        camera.rotation.set(pitch, yaw, 0, 'YXZ')
      } else if (dragging) {
        const dx = event.clientX - lastPointerX
        const dy = event.clientY - lastPointerY
        lastPointerX = event.clientX
        lastPointerY = event.clientY
        yaw += dx * 0.0035
        pitch = THREE.MathUtils.clamp(pitch + dy * 0.003, -1.35, 1.35)
        camera.rotation.set(pitch, yaw, 0, 'YXZ')
      }
    }

    const onPointerDown = (event: PointerEvent) => {
      if (!ready || event.button !== 0) return
      dragging = true
      lastPointerX = event.clientX
      lastPointerY = event.clientY
    }
    const onPointerUp = () => {
      dragging = false
    }

    const onDoubleClick = () => {
      if (ready && document.pointerLockElement !== renderer.domElement) {
        void renderer.domElement.requestPointerLock?.()
      }
    }

    const onWheel = (event: WheelEvent) => {
      if (!ready || !isInterior) return
      event.preventDefault()
      const forward = new THREE.Vector3(0, 0, event.deltaY > 0 ? 1.5 : -1.5).applyAxisAngle(
        new THREE.Vector3(0, 1, 0),
        yaw,
      )
      const next = camera.position.clone().add(forward)
      const minX = walkBounds ? walkBounds.minX : bounds.min.x + 1.2
      const maxX = walkBounds ? walkBounds.maxX : bounds.max.x - 1.2
      const minZ = walkBounds ? walkBounds.minZ : bounds.min.z + 1.2
      const maxZ = walkBounds ? walkBounds.maxZ : bounds.max.z - 1.2
      camera.position.x = THREE.MathUtils.clamp(next.x, minX, maxX)
      camera.position.z = THREE.MathUtils.clamp(next.z, minZ, maxZ)
    }

    window.addEventListener('keydown', onKeyDown)
    window.addEventListener('keyup', onKeyUp)
    window.addEventListener('mousemove', onMouseMove)
    window.addEventListener('pointerup', onPointerUp)
    renderer.domElement.addEventListener('pointerdown', onPointerDown)
    renderer.domElement.addEventListener('dblclick', onDoubleClick)
    renderer.domElement.addEventListener('wheel', onWheel, { passive: false })

    const animate = () => {
      frame = requestAnimationFrame(animate)
      const delta = Math.min(clock.getDelta(), 0.05)
      if (ready && (isInterior || document.pointerLockElement === renderer.domElement || dragging || keys.size > 0)) {
        const forward = Number(keys.has('KeyW') || keys.has('ArrowUp')) - Number(keys.has('KeyS') || keys.has('ArrowDown'))
        const right = Number(keys.has('KeyD') || keys.has('ArrowRight')) - Number(keys.has('KeyA') || keys.has('ArrowLeft'))
        const step = new THREE.Vector3(right, 0, -forward)
        if (step.lengthSq()) {
          const boost = keys.has('ShiftLeft') || keys.has('ShiftRight') ? 2 : 1
          step.normalize().applyAxisAngle(new THREE.Vector3(0, 1, 0), yaw).multiplyScalar(speed * boost * delta)
          const next = camera.position.clone().add(step)
          if (isInterior) {
            const minX = walkBounds ? walkBounds.minX : bounds.min.x + 1.2
            const maxX = walkBounds ? walkBounds.maxX : bounds.max.x - 1.2
            const minZ = walkBounds ? walkBounds.minZ : bounds.min.z + 1.2
            const maxZ = walkBounds ? walkBounds.maxZ : bounds.max.z - 1.2
            camera.position.x = THREE.MathUtils.clamp(next.x, minX, maxX)
            camera.position.z = THREE.MathUtils.clamp(next.z, minZ, maxZ)
            camera.position.y = (walkBounds?.floorY ?? 0) + eyeHeight
          } else {
            const margin = 12
            camera.position.x = THREE.MathUtils.clamp(next.x, bounds.min.x - margin, bounds.max.x + margin)
            camera.position.z = THREE.MathUtils.clamp(next.z, bounds.min.z - margin, bounds.max.z + margin)
            camera.position.y = bounds.min.y + eyeHeight
          }
        }
      }
      renderer.render(scene, camera)
    }
    animate()

    return () => {
      disposed = true
      applyPresetRef.current = null
      cancelAnimationFrame(frame)
      if (document.pointerLockElement === renderer.domElement) void document.exitPointerLock()
      observer.disconnect()
      window.removeEventListener('keydown', onKeyDown)
      window.removeEventListener('keyup', onKeyUp)
      window.removeEventListener('mousemove', onMouseMove)
      window.removeEventListener('pointerup', onPointerUp)
      renderer.domElement.removeEventListener('pointerdown', onPointerDown)
      renderer.domElement.removeEventListener('dblclick', onDoubleClick)
      renderer.domElement.removeEventListener('wheel', onWheel)
      scene.traverse((node) => {
        if (!(node instanceof THREE.Mesh)) return
        node.geometry.dispose()
        for (const material of Array.isArray(node.material) ? node.material : [node.material]) material.dispose()
      })
      renderer.dispose()
      renderer.domElement.remove()
    }
  }, [url, mode, viewpoints, walkBounds, onClose])

  return (
    <div
      className="absolute inset-0 z-30 bg-slate-950 text-white"
      role="dialog"
      aria-label={`Khám phá bên trong ${title}`}
    >
      <div ref={mount} className="absolute inset-0 cursor-grab active:cursor-grabbing" />

      <div className="pointer-events-none absolute left-4 top-4 max-w-xl rounded-xl border border-slate-700/70 bg-slate-950/85 px-4 py-3 text-sm shadow-lg backdrop-blur">
        <strong>{title}</strong>
        <p className="mt-1 text-xs text-slate-300">
          {error ||
            (progress < 100
              ? `Đang tải mô hình nội thất ${progress}%…`
              : 'Kéo chuột để xoay nhìn · WASD / Mũi tên để đi bộ · Cuộn chuột tiến/lùi · Nhấp đúp khóa chuột FPS · Shift đi nhanh')}
        </p>
      </div>

      <button
        type="button"
        onClick={onClose}
        className="absolute right-4 top-4 rounded-xl border border-slate-700/80 bg-slate-950/90 px-4 py-2 text-sm font-semibold text-white shadow-lg hover:bg-slate-800"
      >
        Đóng chế độ bên trong
      </button>

      {viewpoints && viewpoints.length > 0 && progress === 100 && !error && (
        <div className="absolute bottom-5 left-1/2 flex -translate-x-1/2 flex-wrap items-center justify-center gap-2 rounded-2xl border border-slate-700/70 bg-slate-950/85 px-3 py-2 shadow-xl backdrop-blur">
          {viewpoints.map((preset) => {
            const active = activePresetId === preset.id
            return (
              <button
                key={preset.id}
                type="button"
                onClick={() => applyPresetRef.current?.(preset)}
                className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
                  active
                    ? 'bg-emerald-500 text-slate-950 shadow'
                    : 'bg-slate-800/80 text-slate-200 hover:bg-slate-700'
                }`}
              >
                {preset.label}
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}
