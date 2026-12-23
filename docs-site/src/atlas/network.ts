import ForceGraph3D, { type ForceGraph3DInstance } from '3d-force-graph'
import * as T from 'three'
import { edges, groups, nodes, frame } from './relations'

export function mountNetwork(el: HTMLElement, vi: boolean, onPick: (v: string) => void, fail: () => void) {
  const all = nodes.map((n) => ({
    ...n,
    name: vi ? n.vi : n.en,
    color: groups[n.group][2],
    fx: n.x,
    fy: n.y,
    fz: n.z,
  }))
  const links = edges.map((e) => ({ ...e, source: e.from, target: e.to, name: vi ? e.vi : e.en }))
  const graph = new ForceGraph3D(el, {
    controlType: 'orbit',
    rendererConfig: { antialias: true, alpha: true },
  }) as unknown as ForceGraph3DInstance<(typeof all)[number], (typeof links)[number]>
  const sprites = new Map<string, T.Sprite>()
  let focus = nodes.find((n) => n.id === 'api')!
  let bounds = frame(),
    filtered = false,
    viewScale = 1
  function sizeLabel(sprite: T.Sprite, key: string) {
    // A phone can show all nodes, but the full set of labels would overlap.
    const density = Math.min(el.clientWidth / bounds.width, el.clientHeight / bounds.height) * viewScale
    const multiplier = Math.min(2.4, Math.max(1, 0.99 / Math.max(0.01, density)))
    sprite.visible =
      filtered || density > 0.68 || key === focus.id || ['portal', 'web', 'api', 'planner', 'meteo'].includes(key)
    sprite.scale.set(132 * multiplier, 23 * multiplier, 1)
    sprite.position.y = -10 - 10 * multiplier
  }
  const reduced = matchMedia('(prefers-reduced-motion: reduce)')
  graph
    .width(el.clientWidth)
    .height(el.clientHeight)
    .showNavInfo(false)
    .backgroundColor('#0b111e')
    .enableNodeDrag(false)
    .nodeColor('color')
    .nodeOpacity(1)
    .nodeVal((n) => (n.id === 'api' ? 11 : n.group === 3 ? 5 : 3))
    .nodeResolution(18)
    .nodeThreeObjectExtend(true)
    .nodeThreeObject((n) => {
      const canvas = document.createElement('canvas')
      canvas.width = 420
      canvas.height = 72
      const ctx = canvas.getContext('2d')!
      ctx.font = '600 38px "Be Vietnam Pro", Arial'
      ctx.textAlign = 'center'
      ctx.textBaseline = 'middle'
      const w = Math.min(ctx.measureText(n.name).width + 22, 420)
      ctx.fillStyle = '#0b111ee6'
      ctx.fillRect(210 - w / 2, 5, w, 62)
      ctx.fillStyle = '#eff3ff'
      ctx.fillText(n.name, 210, 36, 399)
      const texture = new T.CanvasTexture(canvas)
      texture.colorSpace = T.SRGBColorSpace
      const label = new T.Sprite(
        new T.SpriteMaterial({ map: texture, transparent: true, depthWrite: false, depthTest: false }),
      )
      sizeLabel(label, n.id)
      label.renderOrder = 10
      sprites.set(n.id, label)
      return label
    })
    .onNodeClick((n) => onPick(n.id))
    .linkOpacity(0.86)
    .linkDirectionalArrowRelPos(0.8)
    .linkDirectionalArrowLength(7)
    .cooldownTicks(3)
  const renderer = graph.renderer()
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.65))
  renderer.domElement.addEventListener('webglcontextlost', fail)
  const camera = graph.camera() as T.PerspectiveCamera
  function zoom(level: number) {
    viewScale = level
    sprites.forEach(sizeLabel)
    camera.clearViewOffset()
    camera.zoom = level
    camera.updateProjectionMatrix()
    if (level === 1) return
    const target = new T.Vector3(focus.x, focus.y, focus.z).project(camera)
    const w = el.clientWidth,
      h = el.clientHeight
    if (w && h) camera.setViewOffset(w, h, (target.x * w) / 2, (-target.y * h) / 2, w, h)
  }
  function reset() {
    const { width, height, x, y } = bounds
    const distance =
      Math.max(height, (width * el.clientHeight) / Math.max(1, el.clientWidth)) /
        (2 * Math.tan((camera.fov * Math.PI) / 360)) +
      60
    graph.cameraPosition({ x, y, z: distance }, { x, y, z: 0 }, 0)
    camera.updateMatrixWorld()
  }
  const resize = new ResizeObserver(() => {
    graph.width(el.clientWidth).height(el.clientHeight)
    reset()
    zoom(camera.zoom)
  })
  resize.observe(el)
  const observer = new IntersectionObserver(([e]) =>
    e.isIntersecting ? graph.resumeAnimation() : graph.pauseAnimation(),
  )
  observer.observe(el)
  return {
    reset,
    zoom,
    select(id: string, near: boolean) {
      focus = nodes.find((n) => n.id === id)!
      const related = new Set(edges.filter((e) => e.from === id || e.to === id).flatMap((e) => [e.from, e.to]))
      if (near || filtered) {
        bounds = frame(near ? related : undefined)
        filtered = near
        reset()
      }
      zoom(camera.zoom)
      const active = (l: (typeof links)[number]) => l.from === id || l.to === id
      graph
        .nodeVisibility((n) => !near || related.has(n.id))
        .nodeColor((n) => (n.id === id ? '#fff' : n.color))
        .linkVisibility((l) => !near || active(l))
        .linkColor((l) => (active(l) ? '#ff9452' : '#536a91'))
        .linkWidth((l) => (active(l) ? 1.65 : 0.85))
        .linkDirectionalParticles((l) => (active(l) && !reduced.matches ? 2 : 0))
        .linkDirectionalParticleWidth(2.8)
        .linkDirectionalParticleSpeed(0.006)
      // Fixed nodes stop the solver quickly. Refresh edge buffers after a visibility change.
      graph.graphData({ nodes: all, links })
      sprites.forEach((sprite, key) => {
        sprite.material.opacity = related.has(key) ? 1 : 0.88
      })
    },
    dispose() {
      observer.disconnect()
      resize.disconnect()
      renderer.domElement.removeEventListener('webglcontextlost', fail)
      sprites.forEach((s) => {
        s.material.map?.dispose()
        s.material.dispose()
      })
      graph._destructor()
      renderer.dispose()
      el.replaceChildren()
    },
  }
}
