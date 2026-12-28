import * as THREE from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import type { RoadMode } from './journey'

/** Credits: public/cinema/credits.html. `px` is the longest side on screen, the same at every zoom. */
const MODELS: Record<RoadMode, { file: string; px: number }> = {
  motorcycle: { file: 'vehicle-motorbike', px: 96 },
  car: { file: 'vehicle-car', px: 116 },
  walking: { file: 'vehicle-walk', px: 88 },
}
export const VEHICLE_PX = 180
const FOV = 36.87 // of the map, so the model tilts as the ground does
const rad = THREE.MathUtils.degToRad

/**
 * The vehicle on its own small canvas, for a marker on the map. The map draws with WebGL 1, which three no longer
 * supports, so the two cannot share one canvas. Throws when the browser has no WebGL 2.
 */
export function createVehicle() {
  const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true })
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
  renderer.setSize(VEHICLE_PX, VEHICLE_PX)
  const scene = new THREE.Scene()
  scene.add(new THREE.HemisphereLight(0xffffff, 0x6b7080, 3))
  const sun = new THREE.DirectionalLight(0xffffff, 2.4)
  sun.position.set(-40, 80, 60)
  scene.add(sun)
  const far = VEHICLE_PX / 2 / Math.tan(rad(FOV / 2)) // one unit is one pixel at the ground point
  const camera = new THREE.PerspectiveCamera(FOV, 1, far / 10, far * 3)
  const loaded = new Map<RoadMode, { group: THREE.Group; mixer: THREE.AnimationMixer | null }>()
  const asked = new Set<RoadMode>()
  let gone = false

  const load = async (mode: RoadMode) => {
    if (asked.has(mode)) return
    asked.add(mode)
    const { file, px } = MODELS[mode]
    const { scene: model, animations } = await new GLTFLoader().loadAsync(`/cinema/models/${file}.glb`)
    if (gone) return
    const mixer = animations.length ? new THREE.AnimationMixer(model) : null
    mixer?.clipAction(animations[0]).play()
    mixer?.update(0)
    model.traverse((part) => { part.frustumCulled = false }) // bones move the body away from its stored bounds
    const size = new THREE.Box3().setFromObject(model, true).getSize(new THREE.Vector3())
    model.scale.multiplyScalar(px / Math.max(size.x, size.y, size.z))
    model.updateMatrixWorld(true)
    const box = new THREE.Box3().setFromObject(model, true)
    const middle = box.getCenter(new THREE.Vector3())
    model.position.sub(new THREE.Vector3(middle.x, box.min.y, middle.z))
    const shadow = new THREE.Mesh(new THREE.CircleGeometry(.5, 40), new THREE.MeshBasicMaterial({ color: 0x0e151d, transparent: true, opacity: .3, depthWrite: false }))
    shadow.rotation.x = -Math.PI / 2
    shadow.scale.set((box.max.x - box.min.x) * 1.35, (box.max.z - box.min.z) * 1.15, 1)
    const group = new THREE.Group()
    group.add(shadow, model)
    group.visible = false
    scene.add(group)
    loaded.set(mode, { group, mixer })
  }

  return {
    canvas: renderer.domElement,
    load,
    has: (mode: RoadMode) => loaded.has(mode),
    /** Headings and pitch in degrees, as the map gives them; `seconds` since the last call moves the legs. */
    draw(mode: RoadMode, heading: number, bearing: number, pitch: number, seconds: number) {
      loaded.forEach(({ group }, key) => { group.visible = key === mode })
      const vehicle = loaded.get(mode)
      if (!vehicle) return
      vehicle.mixer?.update(seconds)
      vehicle.group.rotation.y = Math.PI - rad(heading - bearing) // the models face +z, the top of the screen is -z
      camera.position.set(0, Math.cos(rad(pitch)) * far, Math.sin(rad(pitch)) * far)
      camera.rotation.x = rad(pitch - 90)
      renderer.render(scene, camera)
    },
    dispose() {
      gone = true
      scene.traverse((part) => {
        if (!(part instanceof THREE.Mesh)) return
        part.geometry.dispose()
        for (const material of [part.material].flat()) { material.map?.dispose(); material.dispose() }
      })
      renderer.dispose()
      renderer.forceContextLoss()
    },
  }
}
export type Vehicle = ReturnType<typeof createVehicle>
