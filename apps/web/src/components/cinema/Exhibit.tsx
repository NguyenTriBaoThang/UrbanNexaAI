import { useEffect, useRef, useState } from 'react'
import { Moon, RotateCcw, RotateCw, Sun } from 'lucide-react'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { DEFAULT_CALIBRATIONS } from '../3d/landmark/types'
import { landmarks } from './landmarks'

function release(object: THREE.Object3D) {
  object.traverse(node => {
    if (!(node instanceof THREE.Mesh || node instanceof THREE.Line)) return
    node.geometry.dispose()
    for (const material of [node.material].flat()) {
      for (const value of Object.values(material)) if (value instanceof THREE.Texture) value.dispose()
      material.dispose()
    }
  })
}

function earth(lines: [number, number][][], id: string) {
  const globe = new THREE.Group()
  const surface = new THREE.Mesh(new THREE.SphereGeometry(.99, 64, 48),
    new THREE.MeshStandardMaterial({ color: 0x2a5a86, roughness: .85 }))
  globe.add(surface)
  function point(lon: number, lat: number, radius = 1) {
    return new THREE.Vector3().setFromSphericalCoords(radius, THREE.MathUtils.degToRad(90 - lat), THREE.MathUtils.degToRad(lon))
  }
  const outline = new THREE.LineBasicMaterial({ color: 0xffffff })
  for (const row of lines) {
    const geo = new THREE.BufferGeometry().setFromPoints(row.map(([lng, lat]) => point(lng, lat)))
    globe.add(new THREE.Line(geo, outline))
  }
  const grid = new THREE.LineBasicMaterial({ color: 0x7fb0ff, opacity: .35, transparent: true })
  for (let lat = -75; lat < 90; lat += 15) {
    const ring = Array.from({ length: 181 }, (_, i) => point(2*i, lat))
    globe.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(ring), grid))
  }
  for (let lon = -180; lon < 180; lon += 15) {
    const arc = Array.from({ length: 91 }, (_, i) => point(lon, 2*i-90))
    globe.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(arc), grid))
  }
  const { latitude, longitude } = DEFAULT_CALIBRATIONS[id]
  const marker = new THREE.Mesh(new THREE.SphereGeometry(.036, 18, 12), new THREE.MeshBasicMaterial({ color: 0xecc37c }))
  marker.position.copy(point(longitude, latitude, 1.014))
  globe.add(marker)
  globe.rotation.y = -THREE.MathUtils.degToRad(longitude)
  return globe
}

export default function Exhibit({ id, globe, vi }: { id: string; globe: boolean; vi: boolean }) {
  const host = useRef<HTMLDivElement>(null)
  const [status, setStatus] = useState<'loading' | 'ready' | 'fallback'>('loading')
  const [night, setNight] = useState(false)
  const actions = useRef<{ turn: (amount: number) => void; light: (dark: boolean) => void } | undefined>(undefined)
  const label = globe ? (vi ? 'Địa cầu, TP. Hồ Chí Minh' : 'Globe, Ho Chi Minh City') : landmarks[id][vi ? 0 : 1]
  useEffect(() => {
    const mount = host.current!
    setStatus('loading')
    setNight(false)
    let renderer: THREE.WebGLRenderer
    const low = window.matchMedia('(max-width: 760px)').matches || navigator.hardwareConcurrency < 5
    try {
      renderer = new THREE.WebGLRenderer({ antialias: !low, alpha: true, powerPreference: 'low-power' })
    } catch {
      setStatus('fallback')
      return
    }
    const canvas = renderer.domElement
    canvas.setAttribute('aria-hidden', 'true')
    mount.append(canvas)
    const scene = new THREE.Scene()
    const camera = new THREE.PerspectiveCamera(38, 1, .05, 45)
    camera.position.set(0, .54, 3.8)
    const controls = new OrbitControls(camera, canvas)
    controls.enablePan = false
    controls.enableZoom = false
    controls.minPolarAngle = .25
    controls.maxPolarAngle = Math.PI * .57
    controls.update()
    // Preserve vertical page scrolling on touch screens. Buttons also rotate the object.
    if (matchMedia('(pointer: coarse)').matches) {
      controls.enabled = false
      canvas.style.touchAction = 'pan-y'
    }
    const sky = new THREE.HemisphereLight(0xfff2dd, 0x97b2ba, 2.2)
    const key = new THREE.DirectionalLight(0xffe4c0, 2.4)
    key.position.set(-3, 5, 4)
    const rim = new THREE.DirectionalLight(0x96e8ff, 1.1)
    rim.position.set(4, 1, -2)
    const group = new THREE.Group()
    scene.add(group, sky, key, rim)
    // Glass façades have very little diffuse light in the source GLBs.
    const tower = !globe && (id === 'bitexco' || id === 'landmark81')
    if (tower) {
      group.rotation.y = .36
      sky.intensity = 4
      key.intensity = 5
      rim.intensity = 2
    }
    const reduced = matchMedia('(prefers-reduced-motion: reduce)')
    const controller = new AbortController()
    let disposed = false, visible = false, interacted = false, loaded = false, raf = 0
    const render = () => {
      raf = 0
      if (!visible || disposed || document.hidden || !loaded) return
      if (!interacted && !reduced.matches) {
        const r = mount.getBoundingClientRect()
        const offset = (innerHeight * .5 - r.top - r.height * .5) / (r.height + innerHeight)
        group.rotation.y = (tower ? .36 : 0) + offset * (globe ? 1.25 : .75)
        camera.position.z = (3.7 + offset * .5) / Math.min(1, camera.aspect)
        controls.update()
      }
      renderer.render(scene, camera)
    }
    function draw() {
      if (!raf && !disposed) raf = requestAnimationFrame(render)
    }
    function scroll() { if (visible && !interacted && !reduced.matches) draw() }
    function resize() {
      const w = mount.clientWidth, h = mount.clientHeight
      if (!w || !h) return
      renderer.setPixelRatio(Math.min(devicePixelRatio, low ? 1 : 1.65))
      renderer.setSize(w, h)
      camera.aspect = w/h
      camera.position.setLength(3.8 / Math.min(1, camera.aspect))
      camera.updateProjectionMatrix()
      draw()
    }
    const observer = new ResizeObserver(resize)
    observer.observe(mount)
    const io = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; draw() })
    io.observe(mount)
    controls.addEventListener('start', () => { interacted = true })
    controls.addEventListener('change', draw)
    window.addEventListener('scroll', scroll, { passive:true })
    document.addEventListener('visibilitychange', draw)
    reduced.addEventListener('change', draw)
    const fallback = () => { if (!disposed) setStatus('fallback') }
    canvas.addEventListener('webglcontextlost', fallback)
    actions.current = {
      turn: angle => { interacted = true; group.rotation.y += angle; draw() },
      light: dark => {
        sky.intensity = dark ? 1.1 : tower ? 4 : 2.2
        key.color.setHex(dark ? 0xaccaff : 0xffe4c0)
        key.intensity = dark ? 1.7 : tower ? 5 : 2.4
        rim.color.setHex(dark ? 0xffac59 : 0x96e8ff)
        rim.intensity = dark ? 3 : tower ? 2 : 1.1
        draw()
      },
    }
    async function load() {
      const response = await fetch(globe ? '/cinema/coast.json' : '/cinema/models/' + id + '.glb', { signal: controller.signal })
      if (!response.ok) throw new Error('Preview unavailable')
      const mesh = globe ? earth(await response.json(), id) : (await new GLTFLoader().parseAsync(await response.arrayBuffer(), '')).scene
      if (disposed) { release(mesh); return }
      if (!globe) {
        const bounds = new THREE.Box3().setFromObject(mesh)
        const extent = bounds.getSize(new THREE.Vector3())
        const scale = 2 / Math.max(extent.x, extent.y, extent.z)
        mesh.position.sub(bounds.getCenter(new THREE.Vector3()))
        group.scale.setScalar(scale)
      }
      group.add(mesh)
      loaded = true
      resize()
      setStatus('ready')
    }
    void load().catch(fallback)
    return () => {
      disposed = true
      actions.current = undefined
      controller.abort()
      observer.disconnect()
      io.disconnect()
      cancelAnimationFrame(raf)
      window.removeEventListener('scroll', scroll)
      document.removeEventListener('visibilitychange', draw)
      reduced.removeEventListener('change', draw)
      controls.dispose()
      release(scene)
      canvas.removeEventListener('webglcontextlost', fallback)
      renderer.dispose()
      renderer.forceContextLoss()
      canvas.remove()
    }
  }, [id, globe])
  return <div className={'exhibit' + (night ? ' is-night' : '')}>
    <div className="exhibit-mount" ref={host} role="img" aria-label={label}/>
    {status !== 'ready' && <img className="exhibit-fallback" src={'/cinema/' + (globe ? 'river' : id) + '.webp'} alt="" />}
    <div className="exhibit-label" role="status">{label}<small>{status === 'loading' ? (vi ? 'Đang tải…' : 'Loading…') :
      status === 'fallback' ? (vi ? 'Ảnh tĩnh' : 'Static photo') :
        (globe ? (vi ? 'Đường bờ biển: Natural Earth' : 'Coastlines: Natural Earth') : (vi ? 'Mô hình minh họa' : 'Illustrative model'))}</small></div>
    {status === 'ready' && <div className="exhibit-buttons">
      <button aria-label={vi ? 'Xoay trái' : 'Rotate left'} onClick={() => actions.current?.turn(-.4)}><RotateCcw size={18}/></button>
      <button aria-label={vi ? 'Xoay phải' : 'Rotate right'} onClick={() => actions.current?.turn(.4)}><RotateCw size={18}/></button>
      <button aria-pressed={night} aria-label={vi ? 'Ánh sáng đêm' : 'Night lighting'} onClick={() => { actions.current?.light(!night); setNight(!night) }}>{night ? <Sun size={18}/> : <Moon size={18}/>}</button>
    </div>}
  </div>
}
