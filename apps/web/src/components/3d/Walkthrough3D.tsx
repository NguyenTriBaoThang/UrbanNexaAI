import { useEffect, useRef, useState } from 'react'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'
import { restorePalaceTexture } from './landmark/palaceMaterial'
import {
  INTERIOR_LIGHTING_PRESETS,
  createWindUniforms,
  injectWindVertexShader,
  type InteriorLightingPresetId,
} from './interiorShaders'
import type { InteriorSceneConfig, InteriorViewpoint } from './interiorRegistry'

export interface WalkthroughViewpoint {
  id: string
  label: string
  position: [number, number, number]
  lookAt: [number, number, number]
  cutaway?: boolean
}

export interface Walkthrough3DProps {
  url: string
  title: string
  onClose: () => void
  mode?: 'exterior' | 'interior'
  viewpoints?: WalkthroughViewpoint[]
  walkBounds?: { minX: number; maxX: number; minZ: number; maxZ: number; floorY?: number; minY?: number; maxY?: number }
  sceneConfig?: InteriorSceneConfig | null
  fullscreen?: boolean
}

function playMeowSound() {
  try {
    const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext
    const ctx = new AudioCtx()
    const osc = ctx.createOscillator()
    const gain = ctx.createGain()
    osc.type = 'triangle'
    osc.frequency.setValueAtTime(520, ctx.currentTime)
    osc.frequency.exponentialRampToValueAtTime(760, ctx.currentTime + 0.14)
    osc.frequency.exponentialRampToValueAtTime(440, ctx.currentTime + 0.38)
    gain.gain.setValueAtTime(0.001, ctx.currentTime)
    gain.gain.linearRampToValueAtTime(0.14, ctx.currentTime + 0.05)
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.42)
    osc.connect(gain)
    gain.connect(ctx.destination)
    osc.start()
    osc.stop(ctx.currentTime + 0.44)
  } catch {
    // Audio playback may be restricted by browser autoplay policy.
  }
}

export function Walkthrough3D({
  url,
  title,
  onClose,
  mode = 'exterior',
  viewpoints,
  walkBounds,
  sceneConfig = null,
  fullscreen = false,
}: Walkthrough3DProps) {
  const effectiveUrl = sceneConfig?.modelUrl ?? url
  const effectiveTitle = sceneConfig?.titleVi ?? title
  const effectiveMode = sceneConfig ? 'interior' : mode
  const effectiveViewpoints: (WalkthroughViewpoint | InteriorViewpoint)[] =
    sceneConfig?.viewpoints ?? viewpoints ?? []
  const effectiveWalkBounds = sceneConfig?.walkBounds ?? walkBounds
  const isOrbitRoom = sceneConfig?.controlStyle === 'orbit-walk'
  const hasCat = Boolean(sceneConfig?.cat)

  const mount = useRef<HTMLDivElement>(null)
  const applyPresetRef = useRef<((preset: WalkthroughViewpoint) => void) | null>(null)
  const applyLightingRef = useRef<((presetId: InteriorLightingPresetId) => void) | null>(null)
  const catActionsApiRef = useRef<{
    pet: () => void
    patrol: () => void
    idle: () => void
    setWalkMode: (next: 'camera' | 'cat') => void
    toggleInspect: (force?: boolean) => void
    setInspectClip: (clip: 'Idle_Breathe' | 'Play_Happy' | 'Walk_Cycle') => void
    toggleAutoSpin: () => void
    zoomInspect: (delta: number) => void
    resetInspectAngle: () => void
  } | null>(null)
  const dpadStateRef = useRef({ fwd: false, back: false, left: false, right: false })
  const levelEyeRef = useRef<(() => void) | null>(null)

  const [progress, setProgress] = useState(0)
  const [error, setError] = useState('')
  const [activePresetId, setActivePresetId] = useState<string>(effectiveViewpoints[0]?.id ?? '')
  const [lightingId, setLightingId] = useState<InteriorLightingPresetId>('daylight')
  const [walkMode, setWalkMode] = useState<'camera' | 'cat'>('camera')
  const [inspectingCat, setInspectingCat] = useState(false)
  const [inspectClip, setInspectClip] = useState<'Idle_Breathe' | 'Play_Happy' | 'Walk_Cycle'>('Idle_Breathe')
  const [inspectAutoSpin, setInspectAutoSpin] = useState(false)
  const [showDpad, setShowDpad] = useState(false)
  const [toast, setToast] = useState('')
  const toastTimerRef = useRef<number | null>(null)

  const pushToast = (msg: string) => {
    setToast(msg)
    if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current)
    toastTimerRef.current = window.setTimeout(() => setToast(''), 2400)
  }

  useEffect(() => {
    const host = mount.current
    if (!host) return
    let disposed = false
    let frame = 0
    const isInterior = effectiveMode === 'interior'
    const windUniforms = createWindUniforms()

    const scene = new THREE.Scene()
    const baseBgColor = sceneConfig?.backgroundColor ?? (isInterior ? 0x1a1614 : 0xcedbe4)
    scene.background = new THREE.Color(baseBgColor)
    if (sceneConfig?.fog) {
      scene.fog = new THREE.FogExp2(sceneConfig.fog.color, sceneConfig.fog.density)
    } else if (isInterior && !isOrbitRoom) {
      scene.fog = new THREE.FogExp2(0x1f1916, 0.0045)
    }

    const camera = new THREE.PerspectiveCamera(isOrbitRoom ? 52 : isInterior ? 65 : 72, 1, 0.05, isOrbitRoom ? 90 : 2000)
    const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' })
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, isOrbitRoom ? 1.5 : 2))
    renderer.outputColorSpace = THREE.SRGBColorSpace
    if (isInterior) {
      renderer.toneMapping = THREE.ACESFilmicToneMapping
      renderer.toneMappingExposure = isOrbitRoom ? 1.08 : 1.15
    }
    host.appendChild(renderer.domElement)

    let pmrem: THREE.PMREMGenerator | null = null
    let envRenderTarget: THREE.WebGLRenderTarget | null = null
    if (isOrbitRoom) {
      pmrem = new THREE.PMREMGenerator(renderer)
      envRenderTarget = pmrem.fromScene(new RoomEnvironment(), 0.04)
      scene.environment = envRenderTarget.texture
    }

    // Lighting setup
    const hemiLight = isOrbitRoom
      ? new THREE.HemisphereLight(0xfffaf2, 0x7d6c58, 0.9)
      : isInterior
        ? new THREE.HemisphereLight(0xfff5e4, 0x5c4a3d, 1.9)
        : new THREE.HemisphereLight(0xffffff, 0x64748b, 2.3)
    scene.add(hemiLight)

    const keySun = isOrbitRoom
      ? new THREE.DirectionalLight(0xfff8ea, 1.55)
      : isInterior
        ? new THREE.DirectionalLight(0xfff1dc, 1.8)
        : new THREE.DirectionalLight(0xffffff, 2.5)
    if (sceneConfig?.sunPosition) {
      keySun.position.set(...sceneConfig.sunPosition)
    } else {
      keySun.position.set(isInterior ? 12 : 25, isInterior ? 24 : 60, isInterior ? -10 : 30)
    }
    scene.add(keySun)

    let warmAccent: THREE.PointLight | null = null
    if (isOrbitRoom) {
      warmAccent = new THREE.PointLight(0xffcf8a, 2.0, 11.0)
      warmAccent.position.set(...(sceneConfig?.accentLightPosition ?? [0, 2.6, 0]))
      scene.add(warmAccent)
    } else if (isInterior) {
      const sanctuaryLight = new THREE.PointLight(0xffdfad, 65, 45, 1.5)
      sanctuaryLight.position.set(0, 10, -47)
      scene.add(sanctuaryLight)
      const naveLight = new THREE.PointLight(0xffe8c8, 45, 45, 1.5)
      naveLight.position.set(0, 12, -22)
      scene.add(naveLight)
    }

    // Optional OrbitControls for room interiors (Hotel Room & Cat Cafe)
    let controls: OrbitControls | null = null
    if (isOrbitRoom) {
      controls = new OrbitControls(camera, renderer.domElement)
      controls.enableDamping = true
      controls.dampingFactor = 0.07
      controls.minDistance = 0.45
      controls.maxDistance = 15
    }

    let bounds = new THREE.Box3(new THREE.Vector3(-50, 0, -50), new THREE.Vector3(50, 20, 50))
    let eyeHeight = 1.75
    let speed = isOrbitRoom ? 1.85 : isInterior ? 6 : 5
    let ready = false
    let yaw = 0
    let pitch = 0
    let dragging = false
    let lastPointerX = 0
    let lastPointerY = 0
    const keys = new Set<string>()
    const clock = new THREE.Clock()

    // Cutaway & walkable meshes for interactive rooms
    const cutawayNodes: THREE.Object3D[] = []
    const walkableMeshes: THREE.Object3D[] = []
    let camAnim: { pos: THREE.Vector3; target: THREE.Vector3 } | null = null

    // Interactive rigged cat state (for Japandi Cat Cafe)
    let catRoot: THREE.Object3D | null = null
    let mixer: THREE.AnimationMixer | null = null
    const catActions: Record<string, THREE.AnimationAction> = {}
    let currentCatAction: THREE.AnimationAction | null = null
    let walkTarget: THREE.Vector3 | null = null
    let patrolMode = false
    let currentWalkMode: 'camera' | 'cat' = 'camera'
    let playTimer = 0
    let patrolIdx = 0
    let catCenterOffsetY = 0.22

    // 360-degree Close-up Cat Inspection state (levitates cat cleanly in front of camera)
    let inspectState: 'off' | 'active' | 'returning' = 'off'
    const savedCatPos = new THREE.Vector3()
    let savedCatYaw = 0
    let inspectYaw = 0.25
    let inspectPitch = 0.08
    let inspectCurrYaw = 0.25
    let inspectCurrPitch = 0.08
    let inspectDist = 0.92
    let inspectCurrDist = 0.92
    let inspectSpin = false
    let inspectDragging = false
    let inspectLastX = 0
    let inspectLastY = 0
    let inspectBobTime = 0
    let activeInspectClip: 'Idle_Breathe' | 'Play_Happy' | 'Walk_Cycle' = 'Idle_Breathe'

    const inspectLight = hasCat ? new THREE.PointLight(0xfff6e8, 0, 3.4) : null
    if (inspectLight) scene.add(inspectLight)

    const downRaycaster = new THREE.Raycaster()
    const DOWN_DIR = new THREE.Vector3(0, -1, 0)
    const tmpFwd = new THREE.Vector3()
    const tmpRight = new THREE.Vector3()
    const tmpUp = new THREE.Vector3()
    const tmpNegFwd = new THREE.Vector3()
    const tmpMove = new THREE.Vector3()
    const tmpTargetPos = new THREE.Vector3()
    const tmpBasisMat = new THREE.Matrix4()
    const tmpBaseQuat = new THREE.Quaternion()
    const tmpYawQuat = new THREE.Quaternion()
    const tmpPitchQuat = new THREE.Quaternion()
    const tmpFloorQuat = new THREE.Quaternion()
    const tmpFloorEuler = new THREE.Euler()

    const markerRing = new THREE.Mesh(
      new THREE.RingGeometry(0.11, 0.17, 24),
      new THREE.MeshBasicMaterial({ color: 0xe59a54, side: THREE.DoubleSide, transparent: true, opacity: 0.9 }),
    )
    markerRing.rotation.x = -Math.PI / 2
    markerRing.visible = false
    if (hasCat) scene.add(markerRing)

    const playCatClip = (name: string, fade = 0.22) => {
      const next = catActions[name] || Object.values(catActions)[0]
      if (!next || next === currentCatAction) return
      next.reset().fadeIn(fade).play()
      if (currentCatAction) currentCatAction.fadeOut(fade)
      currentCatAction = next
    }

    const resolveCatPosition = (nx: number, nz: number, currentY: number) => {
      const catCfg = sceneConfig?.cat
      let x = catCfg ? THREE.MathUtils.clamp(nx, catCfg.clampX[0], catCfg.clampX[1]) : nx
      let z = catCfg ? THREE.MathUtils.clamp(nz, catCfg.clampZ[0], catCfg.clampZ[1]) : nz
      for (const ob of catCfg?.obstacles ?? []) {
        const ox = x - ob.x
        const oz = z - ob.z
        const d = Math.hypot(ox, oz)
        if (d < ob.r && d > 0.0001) {
          x = ob.x + (ox / d) * ob.r
          z = ob.z + (oz / d) * ob.r
        }
      }
      let targetY = currentY
      if (walkableMeshes.length > 0) {
        downRaycaster.set(new THREE.Vector3(x, currentY + 0.75, z), DOWN_DIR)
        const hits = downRaycaster.intersectObjects(walkableMeshes, true)
        if (hits.length > 0) {
          const valid = hits.find((h) => h.point.y <= currentY + 0.36)
          if (valid) targetY = valid.point.y
        } else {
          targetY = 0
        }
      }
      return { x, y: targetY, z }
    }

    const triggerPetCat = () => {
      if (!catRoot) return
      patrolMode = false
      walkTarget = null
      markerRing.visible = false
      playTimer = 2.6
      playCatClip('Play_Happy', 0.16)
      if (inspectState === 'active') {
        activeInspectClip = 'Play_Happy'
        setInspectClip('Play_Happy')
      }
      playMeowSound()
      pushToast(
        inspectState === 'active'
          ? 'Meow~ Chú mèo đang vui vẻ ngay trước mắt bạn!'
          : 'Meow~ Chú mèo đang vui vẻ tương tác!',
      )
    }

    const setInspectCatMode = (enable: boolean) => {
      if (!catRoot) return
      if (enable && inspectState !== 'active') {
        if (inspectState === 'off') {
          savedCatPos.copy(catRoot.position)
          savedCatYaw = catRoot.rotation.y
        }
        patrolMode = false
        walkTarget = null
        markerRing.visible = false
        camAnim = null
        inspectState = 'active'
        inspectYaw = 0.25
        inspectPitch = 0.08
        inspectCurrYaw = 0.25
        inspectCurrPitch = 0.08
        inspectDist = 0.92
        inspectCurrDist = 0.92
        inspectBobTime = 0
        inspectSpin = false
        activeInspectClip = 'Idle_Breathe'
        if (controls) controls.enabled = false
        playCatClip('Idle_Breathe', 0.2)
        setInspectingCat(true)
        setInspectClip('Idle_Breathe')
        setInspectAutoSpin(false)
        pushToast('Đã bế mèo lên trước camera — kéo chuột để xoay ngắm 360°!')
      } else if (!enable && inspectState === 'active') {
        inspectState = 'returning'
        inspectDragging = false
        inspectSpin = false
        playTimer = 0
        setInspectingCat(false)
        setInspectAutoSpin(false)
        playCatClip('Idle_Breathe', 0.22)
        pushToast('Đang thả chú mèo nhẹ nhàng xuống sàn…')
      }
    }

    catActionsApiRef.current = {
      pet: triggerPetCat,
      patrol: () => {
        if (!catRoot || !sceneConfig?.cat) return
        if (inspectState === 'active') setInspectCatMode(false)
        patrolMode = true
        const pt = sceneConfig.cat.patrolPoints[patrolIdx % sceneConfig.cat.patrolPoints.length]
        walkTarget = new THREE.Vector3(...pt)
        playCatClip('Walk_Cycle', 0.2)
        pushToast('Chú mèo bắt đầu đi dạo quanh quán!')
      },
      idle: () => {
        if (!catRoot) return
        if (inspectState === 'active') {
          activeInspectClip = 'Idle_Breathe'
          setInspectClip('Idle_Breathe')
          playTimer = 0
          playCatClip('Idle_Breathe', 0.2)
          return
        }
        patrolMode = false
        walkTarget = null
        markerRing.visible = false
        playCatClip('Idle_Breathe', 0.25)
      },
      setWalkMode: (next) => {
        if (inspectState === 'active') setInspectCatMode(false)
        currentWalkMode = next
        setWalkMode(next)
        pushToast(
          next === 'camera'
            ? 'WASD: Bạn đang tự đi dạo quanh phòng'
            : 'WASD: Bạn đang điều khiển chú mèo đi quanh quán',
        )
      },
      toggleInspect: (force) => {
        const next = force !== undefined ? force : inspectState !== 'active'
        setInspectCatMode(next)
      },
      setInspectClip: (clip) => {
        if (!catRoot) return
        activeInspectClip = clip
        setInspectClip(clip)
        playTimer = 0
        playCatClip(clip, 0.2)
        if (catActions[clip]) catActions[clip].timeScale = 1.0
      },
      toggleAutoSpin: () => {
        inspectSpin = !inspectSpin
        setInspectAutoSpin(inspectSpin)
      },
      zoomInspect: (delta) => {
        inspectDist = THREE.MathUtils.clamp(inspectDist + delta, 0.55, 1.65)
      },
      resetInspectAngle: () => {
        inspectYaw = 0.25
        inspectPitch = 0.08
        inspectDist = 0.92
      },
    }

    const setCameraLookAt = (
      pos: [number, number, number],
      target: [number, number, number],
      cutaway = false,
      instant = true,
    ) => {
      cutawayNodes.forEach((n) => {
        n.visible = !cutaway
      })
      if (controls) {
        if (instant) {
          camera.position.set(pos[0], pos[1], pos[2])
          controls.target.set(target[0], target[1], target[2])
          controls.update()
          camAnim = null
        } else {
          camAnim = {
            pos: new THREE.Vector3(pos[0], pos[1], pos[2]),
            target: new THREE.Vector3(target[0], target[1], target[2]),
          }
        }
      } else {
        camera.position.set(pos[0], pos[1], pos[2])
        camera.lookAt(target[0], target[1], target[2])
        const dir = camera.getWorldDirection(new THREE.Vector3())
        yaw = Math.atan2(-dir.x, -dir.z)
        pitch = THREE.MathUtils.clamp(Math.asin(THREE.MathUtils.clamp(dir.y, -0.99, 0.99)), -1.35, 1.35)
        camera.rotation.set(pitch, yaw, 0, 'YXZ')
      }
    }

    applyPresetRef.current = (preset: WalkthroughViewpoint) => {
      if (inspectState === 'active') setInspectCatMode(false)
      setCameraLookAt(preset.position, preset.lookAt, Boolean(preset.cutaway), !isOrbitRoom)
      setActivePresetId(preset.id)
    }

    applyLightingRef.current = (presetId: InteriorLightingPresetId) => {
      const p = INTERIOR_LIGHTING_PRESETS[presetId]
      if (!p) return
      setLightingId(presetId)
      renderer.toneMappingExposure = p.exposure
      keySun.intensity = isOrbitRoom ? p.sunIntensity : p.sunIntensity * 1.15
      keySun.color.setHex(p.sunColor)
      hemiLight.intensity = isOrbitRoom ? p.hemiIntensity : p.hemiIntensity * 2.0
      if (warmAccent) warmAccent.intensity = p.accentIntensity
      if (isOrbitRoom) {
        scene.background = new THREE.Color(p.bgOverride ?? baseBgColor)
      }
    }

    levelEyeRef.current = () => {
      if (!controls) return
      camera.getWorldDirection(tmpFwd)
      tmpFwd.y = 0
      if (tmpFwd.lengthSq() < 1e-6) tmpFwd.set(0, 0, -1)
      tmpFwd.normalize()
      camera.position.y = 1.48
      controls.target.copy(camera.position).addScaledVector(tmpFwd, 1.35)
      pushToast('Đã cân bằng tầm mắt người đi bộ (1.48m)')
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
    const loadMainModel = async () => {
      try {
        const mainGltf = await new Promise<{ scene: THREE.Group; animations: THREE.AnimationClip[] }>(
          (resolve, reject) => {
            loader.load(
              effectiveUrl,
              (g) => resolve(g),
              (ev) => {
                if (!disposed && ev.total > 0) {
                  setProgress(Math.min(hasCat ? 75 : 99, Math.round((ev.loaded / ev.total) * (hasCat ? 75 : 100))))
                }
              },
              (err) => reject(err),
            )
          },
        )
        if (disposed) return

        const model = mainGltf.scene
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
          if (sceneConfig) {
            const cutPrefixes = sceneConfig.cutawayPrefixes ?? []
            const cutExact = new Set(sceneConfig.cutawayExactNames ?? [])
            const windDefs = sceneConfig.windPrefixes ?? []
            const walkMatches = sceneConfig.cat?.walkableMeshMatches ?? []

            model.traverse((obj) => {
              if (!(obj instanceof THREE.Mesh)) return
              if (cutExact.has(obj.name) || cutPrefixes.some((pf) => obj.name.startsWith(pf))) {
                cutawayNodes.push(obj)
              }
              if (walkMatches.length > 0 && walkMatches.some((tok) => obj.name === tok || obj.name.includes(tok))) {
                walkableMeshes.push(obj)
              }
              for (const wd of windDefs) {
                if (obj.name.startsWith(wd.prefix)) {
                  injectWindVertexShader(obj.material, windUniforms, wd.amplitude)
                }
              }
            })
          }

          scene.add(model)
          bounds = new THREE.Box3().setFromObject(model)
          eyeHeight = isOrbitRoom ? 1.48 : 1.75
          speed = isOrbitRoom ? 1.85 : 6

          if (sceneConfig?.cat) {
            const catGltf = await loader.loadAsync(sceneConfig.cat.modelUrl)
            if (disposed) return
            catRoot = catGltf.scene
            catRoot.position.set(...sceneConfig.cat.initialPos)
            catRoot.rotation.y = sceneConfig.cat.initialYaw
            scene.add(catRoot)

            const catBox = new THREE.Box3().setFromObject(catRoot)
            const catHeight = catBox.max.y - catBox.min.y
            if (Number.isFinite(catHeight) && catHeight > 0.05) {
              catCenterOffsetY = catHeight * 0.5
            }

            mixer = new THREE.AnimationMixer(catRoot)
            catGltf.animations.forEach((clip) => {
              catActions[clip.name] = mixer!.clipAction(clip)
            })
            playCatClip('Idle_Breathe', 0.0)
          }

          if (effectiveViewpoints.length > 0) {
            const first = effectiveViewpoints[0]
            setCameraLookAt(first.position, first.lookAt, Boolean(first.cutaway), true)
            setActivePresetId(first.id)
          } else {
            const center = bounds.getCenter(new THREE.Vector3())
            setCameraLookAt(
              [center.x, bounds.min.y + eyeHeight, bounds.max.z - Math.min(8, size.z * 0.15)],
              [center.x, bounds.min.y + eyeHeight + 1, bounds.min.z],
              false,
              true,
            )
          }
        } else {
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
            false,
            true,
          )
        }

        ready = true
        setProgress(100)
      } catch {
        if (!disposed) {
          setError('Không tải được file GLB. Kiểm tra đường dẫn hoặc tải lại trang.')
        }
      }
    }
    void loadMainModel()

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.target instanceof HTMLElement && ['INPUT', 'TEXTAREA'].includes(event.target.tagName)) return
      if (
        ['KeyW', 'KeyA', 'KeyS', 'KeyD', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'ShiftLeft', 'ShiftRight'].includes(
          event.code,
        )
      ) {
        event.preventDefault()
      }
      keys.add(event.code)
      if (event.code === 'Space' && !event.repeat && hasCat && catRoot) {
        event.preventDefault()
        triggerPetCat()
      }
      if (event.code === 'Escape') {
        if (inspectState === 'active') {
          setInspectCatMode(false)
        } else if (document.pointerLockElement === renderer.domElement) {
          document.exitPointerLock?.()
        } else {
          onClose()
        }
      }
    }
    const onKeyUp = (event: KeyboardEvent) => keys.delete(event.code)
    const onBlur = () => {
      keys.clear()
      dpadStateRef.current = { fwd: false, back: false, left: false, right: false }
    }

    // FPS mouse controls (only when NOT using OrbitControls)
    const onMouseMove = (event: MouseEvent) => {
      if (!ready || controls) return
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

    const downPt = { x: 0, y: 0 }
    const raycaster = new THREE.Raycaster()
    const pointer = new THREE.Vector2()

    const onPointerDown = (event: PointerEvent) => {
      if (!ready || event.button !== 0) return
      downPt.x = event.clientX
      downPt.y = event.clientY
      if (inspectState === 'active') {
        inspectDragging = true
        inspectLastX = event.clientX
        inspectLastY = event.clientY
        return
      }
      if (!controls) {
        dragging = true
        lastPointerX = event.clientX
        lastPointerY = event.clientY
      }
    }

    const onPointerMoveInspect = (event: PointerEvent) => {
      if (inspectState !== 'active' || !inspectDragging) return
      const dx = event.clientX - inspectLastX
      const dy = event.clientY - inspectLastY
      inspectLastX = event.clientX
      inspectLastY = event.clientY
      inspectYaw += dx * 0.011
      inspectPitch = THREE.MathUtils.clamp(inspectPitch + dy * 0.009, -0.72, 0.78)
    }

    const onPointerUp = (event: PointerEvent) => {
      dragging = false
      inspectDragging = false
      if (!ready || !hasCat || !catRoot || !sceneConfig?.cat) return
      if (Math.hypot(event.clientX - downPt.x, event.clientY - downPt.y) > 6) return
      const rect = renderer.domElement.getBoundingClientRect()
      pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1
      pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1
      raycaster.setFromCamera(pointer, camera)

      if (raycaster.intersectObject(catRoot, true).length > 0) {
        triggerPetCat()
        return
      }
      if (inspectState !== 'off') return
      const hit = raycaster.intersectObjects(walkableMeshes, true)
      if (hit.length > 0) {
        const pt = hit[0].point
        const [minX, maxX] = sceneConfig.cat.clampX
        const [minZ, maxZ] = sceneConfig.cat.clampZ
        if (pt.x > minX - 0.15 && pt.x < maxX + 0.15 && pt.z > minZ - 0.15 && pt.z < maxZ + 0.15) {
          patrolMode = false
          walkTarget = pt.clone()
          markerRing.position.set(pt.x, pt.y + 0.015, pt.z)
          markerRing.visible = true
          playCatClip('Walk_Cycle', 0.18)
        }
      }
    }

    const onDoubleClick = () => {
      if (!controls && ready && document.pointerLockElement !== renderer.domElement) {
        void renderer.domElement.requestPointerLock?.()
      }
    }

    const onWheel = (event: WheelEvent) => {
      if (inspectState === 'active') {
        event.preventDefault()
        inspectDist = THREE.MathUtils.clamp(inspectDist + event.deltaY * 0.0008, 0.55, 1.65)
        return
      }
      if (controls || !ready || !isInterior) return
      event.preventDefault()
      const forward = new THREE.Vector3(0, 0, event.deltaY > 0 ? 1.5 : -1.5).applyAxisAngle(
        new THREE.Vector3(0, 1, 0),
        yaw,
      )
      const next = camera.position.clone().add(forward)
      const minX = effectiveWalkBounds ? effectiveWalkBounds.minX : bounds.min.x + 1.2
      const maxX = effectiveWalkBounds ? effectiveWalkBounds.maxX : bounds.max.x - 1.2
      const minZ = effectiveWalkBounds ? effectiveWalkBounds.minZ : bounds.min.z + 1.2
      const maxZ = effectiveWalkBounds ? effectiveWalkBounds.maxZ : bounds.max.z - 1.2
      camera.position.x = THREE.MathUtils.clamp(next.x, minX, maxX)
      camera.position.z = THREE.MathUtils.clamp(next.z, minZ, maxZ)
    }

    window.addEventListener('keydown', onKeyDown)
    window.addEventListener('keyup', onKeyUp)
    window.addEventListener('blur', onBlur)
    window.addEventListener('mousemove', onMouseMove)
    window.addEventListener('pointermove', onPointerMoveInspect)
    renderer.domElement.addEventListener('pointerdown', onPointerDown)
    renderer.domElement.addEventListener('pointerup', onPointerUp)
    renderer.domElement.addEventListener('dblclick', onDoubleClick)
    renderer.domElement.addEventListener('wheel', onWheel, { passive: false })

    const animate = () => {
      frame = requestAnimationFrame(animate)
      const dt = Math.min(clock.getDelta(), 0.05)
      windUniforms.uTime.value += dt

      if (mixer) mixer.update(dt)
      if (playTimer > 0) {
        playTimer -= dt
        if (playTimer <= 0 && !walkTarget) {
          const fallbackClip = inspectState === 'active' ? activeInspectClip : 'Idle_Breathe'
          playCatClip(fallbackClip, 0.35)
        }
      }

      const dp = dpadStateRef.current
      const inFwd = Number(keys.has('KeyW') || keys.has('ArrowUp') || dp.fwd) - Number(keys.has('KeyS') || keys.has('ArrowDown') || dp.back)
      const inRight = Number(keys.has('KeyD') || keys.has('ArrowRight') || dp.right) - Number(keys.has('KeyA') || keys.has('ArrowLeft') || dp.left)
      const hasMove = inFwd !== 0 || inRight !== 0
      const isRunning = keys.has('ShiftLeft') || keys.has('ShiftRight')

      if (ready && controls) {
        // Orbit-walk interior rooms (Hotel Room / Cat Cafe)
        if (inspectState === 'off' && hasMove && currentWalkMode === 'camera') {
          camAnim = null
          cutawayNodes.forEach((n) => {
            n.visible = true
          })
          camera.getWorldDirection(tmpFwd)
          tmpFwd.y = 0
          if (tmpFwd.lengthSq() < 1e-6) tmpFwd.set(0, 0, -1)
          tmpFwd.normalize()
          tmpRight.crossVectors(tmpFwd, camera.up).normalize()

          tmpMove.set(0, 0, 0).addScaledVector(tmpFwd, inFwd).addScaledVector(tmpRight, inRight).normalize()
          const moveSpeed = isRunning ? 3.1 : 1.75
          const oldX = camera.position.x
          const oldZ = camera.position.z
          let nextX = oldX + tmpMove.x * moveSpeed * dt
          let nextZ = oldZ + tmpMove.z * moveSpeed * dt

          if (effectiveWalkBounds) {
            nextX = THREE.MathUtils.clamp(nextX, effectiveWalkBounds.minX, effectiveWalkBounds.maxX)
            nextZ = THREE.MathUtils.clamp(nextZ, effectiveWalkBounds.minZ, effectiveWalkBounds.maxZ)
            const minY = effectiveWalkBounds.minY ?? 0.75
            const maxY = effectiveWalkBounds.maxY ?? 2.65
            if (camera.position.y > maxY) {
              camera.position.y = THREE.MathUtils.lerp(camera.position.y, 1.48, Math.min(1, dt * 5))
            } else {
              camera.position.y = THREE.MathUtils.clamp(camera.position.y, minY, maxY)
            }
          }
          camera.position.x = nextX
          camera.position.z = nextZ
          controls.target.x += nextX - oldX
          controls.target.z += nextZ - oldZ

          if (camera.position.distanceTo(controls.target) > 2.2) {
            camera.getWorldDirection(tmpFwd)
            const desiredTarget = camera.position.clone().addScaledVector(tmpFwd, 1.45)
            controls.target.lerp(desiredTarget, Math.min(1, dt * 6))
          }
        }

        // Interactive Cat updates
        if (catRoot && sceneConfig?.cat) {
          if (inspectState === 'active') {
            inspectBobTime += dt
            if (inspectSpin && !inspectDragging) {
              inspectYaw += dt * 0.72
            }
            const damp = Math.min(1, dt * 11)
            inspectCurrYaw = THREE.MathUtils.lerp(inspectCurrYaw, inspectYaw, damp)
            inspectCurrPitch = THREE.MathUtils.lerp(inspectCurrPitch, inspectPitch, damp)
            inspectCurrDist = THREE.MathUtils.lerp(inspectCurrDist, inspectDist, Math.min(1, dt * 9))

            // Compute camera basis vectors so the cat floats right in front of the viewer and rotates intuitively
            camera.getWorldDirection(tmpFwd).normalize()
            tmpRight.set(1, 0, 0).applyQuaternion(camera.quaternion).normalize()
            tmpUp.set(0, 1, 0).applyQuaternion(camera.quaternion).normalize()
            tmpNegFwd.copy(tmpFwd).negate()

            const targetScale = 1.18
            const bobY = Math.sin(inspectBobTime * 2.2) * 0.016
            tmpTargetPos
              .copy(camera.position)
              .addScaledVector(tmpFwd, inspectCurrDist)
              .addScaledVector(tmpUp, -catCenterOffsetY * targetScale - 0.03 + bobY)

            tmpBasisMat.makeBasis(tmpRight, tmpUp, tmpNegFwd)
            tmpBaseQuat.setFromRotationMatrix(tmpBasisMat)
            tmpYawQuat.setFromAxisAngle(tmpUp, inspectCurrYaw)
            tmpPitchQuat.setFromAxisAngle(tmpRight, inspectCurrPitch)
            tmpBaseQuat.premultiply(tmpYawQuat).premultiply(tmpPitchQuat)

            catRoot.position.lerp(tmpTargetPos, Math.min(1, dt * 9))
            catRoot.quaternion.slerp(tmpBaseQuat, Math.min(1, dt * 11))
            const nextScale = THREE.MathUtils.lerp(catRoot.scale.x, targetScale, Math.min(1, dt * 9))
            catRoot.scale.setScalar(nextScale)

            if (inspectLight) {
              inspectLight.position
                .copy(camera.position)
                .addScaledVector(tmpFwd, Math.max(0.25, inspectCurrDist - 0.55))
                .addScaledVector(tmpUp, 0.35)
                .addScaledVector(tmpRight, 0.25)
              inspectLight.intensity = THREE.MathUtils.lerp(inspectLight.intensity, 1.9, Math.min(1, dt * 6))
            }
          } else if (inspectState === 'returning') {
            tmpFloorEuler.set(0, savedCatYaw, 0)
            tmpFloorQuat.setFromEuler(tmpFloorEuler)
            catRoot.position.lerp(savedCatPos, Math.min(1, dt * 10))
            catRoot.quaternion.slerp(tmpFloorQuat, Math.min(1, dt * 10))
            const nextScale = THREE.MathUtils.lerp(catRoot.scale.x, 1.0, Math.min(1, dt * 10))
            catRoot.scale.setScalar(nextScale)
            if (inspectLight) {
              inspectLight.intensity = THREE.MathUtils.lerp(inspectLight.intensity, 0, Math.min(1, dt * 8))
            }
            if (catRoot.position.distanceTo(savedCatPos) < 0.02 && Math.abs(catRoot.scale.x - 1.0) < 0.015) {
              catRoot.position.copy(savedCatPos)
              catRoot.rotation.set(0, savedCatYaw, 0)
              catRoot.scale.setScalar(1.0)
              if (inspectLight) inspectLight.intensity = 0
              inspectState = 'off'
              if (controls) controls.enabled = true
            }
          } else {
            const prevX = catRoot.position.x
            const prevY = catRoot.position.y
            const prevZ = catRoot.position.z

            if (hasMove && currentWalkMode === 'cat') {
            walkTarget = null
            patrolMode = false
            markerRing.visible = false
            playTimer = 0

            camera.getWorldDirection(tmpFwd)
            tmpFwd.y = 0
            if (tmpFwd.lengthSq() < 1e-6) tmpFwd.set(0, 0, -1)
            tmpFwd.normalize()
            tmpRight.crossVectors(tmpFwd, camera.up).normalize()
            tmpMove.set(0, 0, 0).addScaledVector(tmpFwd, inFwd).addScaledVector(tmpRight, inRight).normalize()

            const catSpeed = isRunning ? 1.65 : 0.95
            const resolved = resolveCatPosition(
              catRoot.position.x + tmpMove.x * catSpeed * dt,
              catRoot.position.z + tmpMove.z * catSpeed * dt,
              catRoot.position.y,
            )
            catRoot.position.x = resolved.x
            catRoot.position.z = resolved.z
            catRoot.position.y = THREE.MathUtils.lerp(catRoot.position.y, resolved.y, 0.22)

            const targetYaw = Math.atan2(tmpMove.x, tmpMove.z)
            let diff = targetYaw - catRoot.rotation.y
            while (diff > Math.PI) diff -= Math.PI * 2
            while (diff < -Math.PI) diff += Math.PI * 2
            catRoot.rotation.y += diff * Math.min(1, dt * 10)

            playCatClip('Walk_Cycle', 0.14)
            if (catActions.Walk_Cycle) catActions.Walk_Cycle.timeScale = isRunning ? 1.6 : 1.1

            camera.position.x += catRoot.position.x - prevX
            camera.position.y += catRoot.position.y - prevY
            camera.position.z += catRoot.position.z - prevZ
            controls.target.lerp(
              new THREE.Vector3(catRoot.position.x, catRoot.position.y + 0.28, catRoot.position.z),
              Math.min(1, dt * 6),
            )
          } else if (walkTarget) {
            const dx = walkTarget.x - catRoot.position.x
            const dz = walkTarget.z - catRoot.position.z
            const dist = Math.hypot(dx, dz)
            if (dist > 0.07) {
              const step = Math.min(dist, 0.95 * dt)
              const resolved = resolveCatPosition(
                catRoot.position.x + (dx / dist) * step,
                catRoot.position.z + (dz / dist) * step,
                catRoot.position.y,
              )
              catRoot.position.x = resolved.x
              catRoot.position.z = resolved.z
              catRoot.position.y = THREE.MathUtils.lerp(catRoot.position.y, resolved.y, 0.18)

              const targetYaw = Math.atan2(dx, dz)
              let diff = targetYaw - catRoot.rotation.y
              while (diff > Math.PI) diff -= Math.PI * 2
              while (diff < -Math.PI) diff += Math.PI * 2
              catRoot.rotation.y += diff * Math.min(1, dt * 7)
              if (catActions.Walk_Cycle) catActions.Walk_Cycle.timeScale = 1.1
            } else if (patrolMode) {
              patrolIdx = (patrolIdx + 1) % sceneConfig.cat.patrolPoints.length
              walkTarget = new THREE.Vector3(...sceneConfig.cat.patrolPoints[patrolIdx])
            } else {
              walkTarget = null
              markerRing.visible = false
              playCatClip('Idle_Breathe', 0.25)
            }
            } else if (playTimer <= 0 && currentCatAction === catActions.Walk_Cycle) {
              playCatClip('Idle_Breathe', 0.22)
            }
          }
        }

        if (camAnim) {
          camera.position.lerp(camAnim.pos, 0.08)
          controls.target.lerp(camAnim.target, 0.08)
          if (camera.position.distanceTo(camAnim.pos) < 0.03) camAnim = null
        }

        controls.update()
      } else if (ready && (isInterior || document.pointerLockElement === renderer.domElement || dragging || keys.size > 0)) {
        // Cathedral / exterior FPS navigation
        const step = new THREE.Vector3(inRight, 0, -inFwd)
        if (step.lengthSq()) {
          const boost = isRunning ? 2 : 1
          step.normalize().applyAxisAngle(new THREE.Vector3(0, 1, 0), yaw).multiplyScalar(speed * boost * dt)
          const next = camera.position.clone().add(step)
          if (isInterior) {
            const minX = effectiveWalkBounds ? effectiveWalkBounds.minX : bounds.min.x + 1.2
            const maxX = effectiveWalkBounds ? effectiveWalkBounds.maxX : bounds.max.x - 1.2
            const minZ = effectiveWalkBounds ? effectiveWalkBounds.minZ : bounds.min.z + 1.2
            const maxZ = effectiveWalkBounds ? effectiveWalkBounds.maxZ : bounds.max.z - 1.2
            camera.position.x = THREE.MathUtils.clamp(next.x, minX, maxX)
            camera.position.z = THREE.MathUtils.clamp(next.z, minZ, maxZ)
            camera.position.y = (effectiveWalkBounds?.floorY ?? 0) + eyeHeight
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
      applyLightingRef.current = null
      catActionsApiRef.current = null
      levelEyeRef.current = null
      cancelAnimationFrame(frame)
      if (mixer) mixer.stopAllAction()
      if (controls) controls.dispose()
      if (document.pointerLockElement === renderer.domElement) void document.exitPointerLock()
      observer.disconnect()
      window.removeEventListener('keydown', onKeyDown)
      window.removeEventListener('keyup', onKeyUp)
      window.removeEventListener('blur', onBlur)
      window.removeEventListener('mousemove', onMouseMove)
      window.removeEventListener('pointermove', onPointerMoveInspect)
      renderer.domElement.removeEventListener('pointerdown', onPointerDown)
      renderer.domElement.removeEventListener('pointerup', onPointerUp)
      renderer.domElement.removeEventListener('dblclick', onDoubleClick)
      renderer.domElement.removeEventListener('wheel', onWheel)
      scene.traverse((node) => {
        if (!(node instanceof THREE.Mesh)) return
        node.geometry.dispose()
        const mats = Array.isArray(node.material) ? node.material : [node.material]
        for (const m of mats) {
          if (!m) continue
          const std = m as THREE.MeshStandardMaterial
          std.map?.dispose()
          std.normalMap?.dispose()
          std.roughnessMap?.dispose()
          std.metalnessMap?.dispose()
          std.emissiveMap?.dispose()
          m.dispose()
        }
      })
      envRenderTarget?.dispose()
      pmrem?.dispose()
      renderer.dispose()
      renderer.domElement.remove()
    }
  }, [effectiveUrl, effectiveMode, sceneConfig, isOrbitRoom, hasCat, onClose])

  const bindDpad = (dir: 'fwd' | 'back' | 'left' | 'right') => ({
    onPointerDown: (e: React.PointerEvent<HTMLButtonElement>) => {
      e.preventDefault()
      dpadStateRef.current[dir] = true
    },
    onPointerUp: () => {
      dpadStateRef.current[dir] = false
    },
    onPointerLeave: () => {
      dpadStateRef.current[dir] = false
    },
    onPointerCancel: () => {
      dpadStateRef.current[dir] = false
    },
  })

  return (
    <div
      className={`${fullscreen ? 'fixed inset-0 z-[1400]' : 'absolute inset-0 z-30'} bg-sheet text-ink`}
      role="dialog"
      aria-modal={fullscreen ? 'true' : undefined}
      aria-label={`Khám phá bên trong ${effectiveTitle}`}
    >
      <div ref={mount} className="absolute inset-0 cursor-grab active:cursor-grabbing" />

      {/* Loading Poster Overlay */}
      {progress < 100 && !error && (
        <div className="absolute inset-0 z-20 flex flex-col items-center justify-center gap-3 bg-paper/95 backdrop-blur-sm">
          {sceneConfig?.posterUrl && (
            <img
              src={sceneConfig.posterUrl}
              alt={effectiveTitle}
              className="max-h-[42vh] max-w-[82vw] rounded-2xl border border-line object-cover shadow-xl"
            />
          )}
          <p className="text-sm font-semibold text-ink">
            Đang tải mô hình nội thất 3D ({progress}%)…
          </p>
          <div className="h-2 w-64 overflow-hidden rounded-full bg-line/40">
            <div
              className="h-full rounded-full bg-plate transition-all duration-200"
              style={{ width: `${Math.max(8, progress)}%` }}
            />
          </div>
        </div>
      )}

      {/* Top Left Title & Instructions */}
      <div className="pointer-events-none absolute left-4 top-4 z-30 max-w-md rounded-xl border border-line bg-sheet/95 px-4 py-3 text-sm shadow-lg backdrop-blur">
        <strong className="block leading-snug">{effectiveTitle}</strong>
        <p className="mt-1 text-xs text-muted">
          {error ||
            (progress < 100
              ? `Đang tải mô hình nội thất ${progress}%…`
              : inspectingCat
                ? 'Đang bế mèo ngắm 360° · Kéo chuột xoay mọi góc · Cuộn phóng to/thu nhỏ · Click mèo vuốt ve · Esc thả xuống sàn'
                : hasCat
                  ? 'Kéo xoay · WASD đi quanh phòng · Click sàn gọi mèo · Click mèo (hoặc Space) vuốt ve'
                  : isOrbitRoom
                    ? 'Kéo xoay 360° · Cuộn phóng to/thu nhỏ · WASD / Mũi tên đi bộ quanh phòng · Shift đi nhanh'
                    : 'Kéo chuột xoay nhìn · WASD / Mũi tên đi bộ · Cuộn tiến/lùi · Nhấp đúp khóa chuột FPS')}
        </p>
      </div>

      {/* Top Right Controls: Lighting Presets + D-Pad toggle + Close */}
      <div className="absolute right-4 top-4 z-30 flex flex-wrap items-center justify-end gap-2">
        {isOrbitRoom && progress === 100 && !error && (
          <div className="flex items-center gap-1 rounded-xl border border-line bg-sheet/95 p-1 shadow-lg backdrop-blur">
            {(['daylight', 'sunset', 'night'] as InteriorLightingPresetId[]).map((pid) => {
              const p = INTERIOR_LIGHTING_PRESETS[pid]
              return (
                <button
                  key={pid}
                  type="button"
                  onClick={() => applyLightingRef.current?.(pid)}
                  className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                    lightingId === pid ? 'bg-plate text-plate-ink' : 'text-ink hover:bg-paper'
                  }`}
                >
                  {p.labelVi}
                </button>
              )
            })}
          </div>
        )}

        {isOrbitRoom && progress === 100 && !error && (
          <button
            type="button"
            onClick={() => setShowDpad((v) => !v)}
            className={`rounded-xl border border-line px-3 py-2 text-xs font-semibold shadow-lg transition ${
              showDpad ? 'bg-plate text-plate-ink' : 'bg-sheet/95 text-ink hover:bg-paper'
            }`}
          >
            {showDpad ? 'Ẩn D-Pad' : 'D-Pad đi bộ'}
          </button>
        )}

        <button
          type="button"
          onClick={onClose}
          className="rounded-xl border border-line bg-sheet/95 px-4 py-2 text-sm font-semibold text-ink shadow-lg hover:bg-paper"
        >
          Đóng chế độ bên trong
        </button>
      </div>

      {/* Interactive Cat Action Bar (Japandi Cat Cafe only) */}
      {hasCat && progress === 100 && !error && (
        <div className="absolute right-4 top-20 z-30 flex w-60 flex-col gap-1.5 rounded-2xl border border-line bg-sheet/95 p-3 text-xs shadow-xl backdrop-blur">
          <div className="font-bold uppercase tracking-wider text-muted">Tương tác Mèo 3D (44 khớp)</div>
          <button
            type="button"
            onClick={() => catActionsApiRef.current?.toggleInspect()}
            className={`rounded-lg px-3 py-2 text-left font-bold shadow-sm transition ${
              inspectingCat
                ? 'bg-mark text-mark-ink hover:opacity-95'
                : 'bg-plate text-plate-ink hover:opacity-95'
            }`}
          >
            {inspectingCat ? '⬇ Thả mèo xuống sàn' : '🐾 Bế mèo lên ngắm 360°'}
          </button>
          <button
            type="button"
            onClick={() => catActionsApiRef.current?.pet()}
            className="rounded-lg border border-line bg-paper px-3 py-1.5 text-left font-semibold text-ink hover:bg-sheet"
          >
            Vuốt ve / Vui chơi (Meow~)
          </button>
          {!inspectingCat && (
            <>
              <button
                type="button"
                onClick={() => catActionsApiRef.current?.patrol()}
                className="rounded-lg border border-line bg-paper px-3 py-1.5 text-left font-semibold text-ink hover:bg-sheet"
              >
                Mèo tự đi dạo quanh quán
              </button>
              <button
                type="button"
                onClick={() => catActionsApiRef.current?.idle()}
                className="rounded-lg border border-line bg-paper px-3 py-1.5 text-left font-semibold text-ink hover:bg-sheet"
              >
                Mèo đứng thư giãn
              </button>
              <button
                type="button"
                onClick={() => catActionsApiRef.current?.setWalkMode(walkMode === 'camera' ? 'cat' : 'camera')}
                className="mt-1 rounded-lg border border-line bg-sheet px-3 py-1.5 text-left font-semibold text-ink hover:bg-paper"
              >
                WASD: {walkMode === 'camera' ? 'Đi quanh phòng' : 'Điều khiển Mèo'}
              </button>
            </>
          )}
        </div>
      )}

      {/* Optional On-Screen Walk D-Pad */}
      {showDpad && isOrbitRoom && progress === 100 && !error && (
        <div className="absolute bottom-24 left-5 z-30 grid grid-cols-3 gap-1.5 rounded-2xl border border-line bg-sheet/90 p-2 shadow-xl backdrop-blur">
          <span />
          <button type="button" {...bindDpad('fwd')} className="h-10 w-10 rounded-lg border border-line bg-paper font-bold text-ink active:bg-plate active:text-plate-ink" aria-label="Đi tới">▲</button>
          <span />
          <button type="button" {...bindDpad('left')} className="h-10 w-10 rounded-lg border border-line bg-paper font-bold text-ink active:bg-plate active:text-plate-ink" aria-label="Sang trái">◀</button>
          <button type="button" onClick={() => levelEyeRef.current?.()} className="h-10 w-10 rounded-lg border border-line bg-paper text-xs font-bold text-ink" title="Cân bằng tầm mắt">●</button>
          <button type="button" {...bindDpad('right')} className="h-10 w-10 rounded-lg border border-line bg-paper font-bold text-ink active:bg-plate active:text-plate-ink" aria-label="Sang phải">▶</button>
          <span />
          <button type="button" {...bindDpad('back')} className="h-10 w-10 rounded-lg border border-line bg-paper font-bold text-ink active:bg-plate active:text-plate-ink" aria-label="Đi lùi">▼</button>
          <span />
        </div>
      )}

      {/* Toast Pill */}
      {toast && (
        <div className="pointer-events-none absolute left-1/2 top-20 z-30 -translate-x-1/2 rounded-full border border-line bg-plate px-4 py-1.5 text-xs font-semibold text-plate-ink shadow-xl">
          {toast}
        </div>
      )}

      {/* Bottom Bar: 360° Cat Inspection Controls OR Room Camera Viewpoints */}
      {inspectingCat && hasCat && progress === 100 && !error ? (
        <div className="absolute bottom-5 left-1/2 z-30 flex max-w-[94vw] -translate-x-1/2 flex-wrap items-center justify-center gap-1.5 rounded-2xl border border-line bg-sheet/95 px-3 py-2 text-xs shadow-2xl backdrop-blur">
          {(
            [
              ['Idle_Breathe', 'Thư giãn'],
              ['Play_Happy', 'Vui chơi'],
              ['Walk_Cycle', 'Bước đi'],
            ] as const
          ).map(([clipId, label]) => (
            <button
              key={clipId}
              type="button"
              onClick={() => catActionsApiRef.current?.setInspectClip(clipId)}
              className={`rounded-xl px-3 py-1.5 font-semibold transition ${
                inspectClip === clipId ? 'bg-plate text-plate-ink shadow' : 'bg-paper text-ink hover:bg-sheet'
              }`}
            >
              {label}
            </button>
          ))}
          <span className="mx-1 h-4 w-px bg-line" aria-hidden="true" />
          <button
            type="button"
            onClick={() => catActionsApiRef.current?.toggleAutoSpin()}
            className={`rounded-xl px-3 py-1.5 font-semibold transition ${
              inspectAutoSpin ? 'bg-plate text-plate-ink shadow' : 'bg-paper text-ink hover:bg-sheet'
            }`}
          >
            {inspectAutoSpin ? 'Dừng xoay 360°' : 'Tự xoay 360°'}
          </button>
          <button
            type="button"
            onClick={() => catActionsApiRef.current?.zoomInspect(-0.18)}
            className="rounded-xl bg-paper px-2.5 py-1.5 font-bold text-ink hover:bg-sheet"
            title="Phóng to mèo"
            aria-label="Phóng to mèo"
          >
            +
          </button>
          <button
            type="button"
            onClick={() => catActionsApiRef.current?.zoomInspect(0.18)}
            className="rounded-xl bg-paper px-2.5 py-1.5 font-bold text-ink hover:bg-sheet"
            title="Thu nhỏ mèo"
            aria-label="Thu nhỏ mèo"
          >
            −
          </button>
          <button
            type="button"
            onClick={() => catActionsApiRef.current?.resetInspectAngle()}
            className="rounded-xl bg-paper px-3 py-1.5 font-semibold text-ink hover:bg-sheet"
          >
            Reset góc
          </button>
          <button
            type="button"
            onClick={() => catActionsApiRef.current?.toggleInspect(false)}
            className="rounded-xl bg-mark px-3 py-1.5 font-bold text-mark-ink shadow"
          >
            Thả mèo xuống sàn
          </button>
        </div>
      ) : (
        effectiveViewpoints.length > 0 &&
        progress === 100 &&
        !error && (
          <div className="absolute bottom-5 left-1/2 z-30 flex max-w-[94vw] -translate-x-1/2 flex-wrap items-center justify-center gap-2 rounded-2xl border border-line bg-sheet/95 px-3 py-2 shadow-xl backdrop-blur">
            {effectiveViewpoints.map((preset) => {
              const active = activePresetId === preset.id
              return (
                <button
                  key={preset.id}
                  type="button"
                  onClick={() => applyPresetRef.current?.(preset)}
                  className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
                    active ? 'bg-plate text-plate-ink shadow' : 'bg-paper text-ink hover:bg-sheet'
                  }`}
                >
                  {preset.label}
                </button>
              )
            })}
          </div>
        )
      )}
    </div>
  )
}
