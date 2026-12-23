import * as T from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { paths, sites } from './routes.json'

type District = { roads: [number, number[][]][]; buildings: number[][] }
type Model = [string, number[], number, number]
const models: Model[] = [
  ['tower', sites.Bitexco, 349, 0.45],
  ['market', sites['Chợ'], 159, 0],
  ['palace', sites.Dinh, 194, 1.1],
  ['cathedral', sites['Nhà thờ'], 135, 2.3],
  ['opera', sites['Nhà hát'], 115, 0.8],
]
export interface View {
  mode: number
  progress: number
  reset: number
  zoom: number
  focus: number
}
const point = (p: number[], y = 0) => new T.Vector3(p[0], y, p[1])
const basic = (color: number) => new T.MeshBasicMaterial({ color })
const glow = (color: number, opacity: number) =>
  new T.MeshBasicMaterial({
    color,
    transparent: true,
    opacity,
    depthWrite: false,
    blending: T.AdditiveBlending,
    side: T.DoubleSide,
  })
function structures(data: District) {
  const city = new T.Group()
  const base = (y: number, thickness: number, shade: number, size: number) => {
    const g = new T.BoxGeometry(1300 + size, thickness, 1180 + size)
    const obj = new T.Mesh(g, new T.MeshPhongMaterial({ color: shade, shininess: 15 }))
    obj.position.y = y
    const edge = new T.LineSegments(
      new T.EdgesGeometry(g),
      new T.LineBasicMaterial({ color: size ? 0x516282 : 0x7785a0 }),
    )
    obj.add(edge)
    city.add(obj)
  }
  base(-52, 11, 0x263145, 20)
  base(-34, 26, 0x141d2f, 10)
  base(-9, 18, 0x293550, 0)
  // One mesh for street ribbons, with a fine luminous centre line on larger roads.
  const strips: number[] = [],
    lights: number[] = []
  for (const [width, points] of data.roads) {
    for (let i = 1; i < points.length; i++) {
      const [x, z] = points[i - 1],
        [u, v] = points[i]
      const r = width / Math.max(1, Math.hypot(x - u, z - v)),
        dx = (z - v) * r,
        dy = (u - x) * r
      strips.push(
        x + dx,
        0.6,
        z + dy,
        x - dx,
        0.6,
        z - dy,
        u - dx,
        0.6,
        v - dy,
        x + dx,
        0.6,
        z + dy,
        u - dx,
        0.6,
        v - dy,
        u + dx,
        0.6,
        v + dy,
      )
      if (width >= 6) lights.push(x, 1, z, u, 1, v)
    }
  }
  function positions(numbers: number[]) {
    return new T.BufferGeometry().setAttribute('position', new T.Float32BufferAttribute(numbers, 3))
  }
  const road = basic(0x12192c)
  road.side = T.DoubleSide
  city.add(
    new T.Mesh(positions(strips), road),
    new T.LineSegments(
      positions(lights),
      new T.LineBasicMaterial({ color: 0x8093bb, transparent: true, opacity: 0.48 }),
    ),
  )
  const shape = new T.BoxGeometry()
  const material = new T.ShaderMaterial({
    vertexShader: `
    varying vec2 vUV; varying vec3 vNormal; varying vec3 dims; varying float seed;
    void main(){
      vUV=uv; vNormal=normal;
      dims=vec3(length(instanceMatrix[0].xyz),length(instanceMatrix[1].xyz),length(instanceMatrix[2].xyz));
      seed=fract(sin(float(gl_InstanceID)*109.1)*2457.);
      gl_Position=projectionMatrix*modelViewMatrix*instanceMatrix*vec4(position,1.);
    }`,
    fragmentShader: `
    varying vec2 vUV; varying vec3 vNormal; varying vec3 dims; varying float seed;
    void main(){
      vec2 d=abs(vNormal.x)>.5?dims.zy:dims.xy;
      vec2 c=vUV*max(vec2(2.),floor(d/vec2(5.,5.5)));
      vec2 cell=fract(c);
      vec2 edge=min(vUV,1.-vUV)/max(vec2(.0001),fwidth(vUV));
      float rim=1.-smoothstep(0.,.82,min(edge.x,edge.y));
      vec3 ink=vec3(.066,.084,.118);
      vec3 col=mix(ink,vec3(.16,.20,.286),.48+vNormal.x*.44-vNormal.z*.25);
      col*=.38+.82*vUV.y+seed*.42;
      if(vNormal.y>.5){
        col=vec3(.17,.207,.298)*(.54+seed*.94);
        col+=vec3(.04,.07,.11)*step(.1,min(min(vUV.x,vUV.y),min(1.-vUV.x,1.-vUV.y)));
      }else{
        float lit=fract(sin(dot(floor(c),vec2(55.6,34.47))+seed*8.)*3694.);
        float window=step(.24,cell.x)*step(.29,cell.y)*step(cell.x,.76)*step(cell.y,.63);
        col+=mix(vec3(.15,.22,.37),vec3(1.,.51,.17),step(.80,lit))*window*step(.49,lit)*.9;
      }
      gl_FragColor=vec4(col+rim*vec3(.12,.16,.22),1.);
    }`,
  })
  const blocks = new T.InstancedMesh(shape, material, data.buildings.length * 2)
  const obj = new T.Object3D()
  let idx = 0
  function block(x: number, y: number, z: number, w: number, h: number, d: number) {
    obj.position.set(x, y, z)
    obj.scale.set(w, h, d)
    obj.rotation.y = (43 * Math.PI) / 180
    obj.updateMatrix()
    blocks.setMatrixAt(idx++, obj.matrix)
  }
  for (const [x, z, w, d, h] of data.buildings) {
    block(x, h / 2, z, w, h, d)
    if (h > 27) block(x, h + 2, z, w * 0.55, 4, d * 0.54)
  }
  blocks.count = idx
  city.add(blocks)
  return city
}

function sculpture(model: Model, bytes: ArrayBuffer) {
  const [name, at, size, rotation] = model
  const n = new DataView(bytes).getUint32(0, true)
  const g = new T.BufferGeometry()
  g.setAttribute(
    'position',
    new T.BufferAttribute(
      Float32Array.from(new Uint16Array(bytes, 4, n * 3), (v) => v / 65535),
      3,
    ),
  )
  g.setIndex(new T.BufferAttribute(new Uint16Array(bytes, 4 + 6 * n), 1))
  g.center()
  g.computeVertexNormals()
  const height = g.boundingBox!.max.y * size
  const body = new T.Mesh(
    g,
    new T.MeshStandardMaterial({
      color: name === 'tower' ? 0x91afee : 0xe7c59f,
      roughness: 0.75,
      metalness: 0.25,
      side: T.DoubleSide,
    }),
  )
  body.scale.setScalar(size)
  body.position.copy(point(at, height + 2))
  body.rotation.y = rotation
  body.add(
    new T.Mesh(
      g,
      new T.MeshBasicMaterial({
        color: name === 'tower' ? 0x90b8ff : 0xffb475,
        wireframe: true,
        transparent: true,
        opacity: 0.13,
        depthWrite: false,
      }),
    ),
  )
  return body
}
function createPath(points: number[][]) {
  const line = new T.CurvePath<T.Vector3>()
  for (let i = 1; i < points.length; i++) {
    const a = point(points[i - 1], 12),
      b = point(points[i], 12)
    if (!a.equals(b)) line.add(new T.LineCurve3(a, b))
  }
  const group = new T.Group()
  for (const [rad, opacity] of [
    [22, 0.045],
    [13, 0.13],
    [7, 0.45],
    [4.5, 1],
    [1.9, 1],
  ]) {
    const mat = opacity < 1 ? glow(0xff5909, opacity) : basic(rad < 2 ? 0xffedac : 0xff7214)
    mat.depthTest = false
    const ribbon = new T.Mesh(new T.TubeGeometry(line, 245, rad, 6, false), mat)
    ribbon.renderOrder = 30 - rad
    group.add(ribbon)
  }
  for (const p of [points[0], points.at(-1)!]) {
    const beam = new T.Mesh(new T.CylinderGeometry(1.05, 1.05, 118), basic(0xffb15c))
    beam.position.copy(point(p, 70))
    group.add(beam)
    for (const r of [14, 29, 43]) {
      const disc = new T.Mesh(new T.RingGeometry(r === 14 ? 0 : r - 2, r, 48), glow(0xff992e, r === 43 ? 0.35 : 1))
      disc.material.depthTest = false
      disc.position.copy(point(p, 13))
      disc.rotation.x = -Math.PI / 2
      disc.renderOrder = 32
      group.add(disc)
    }
  }
  return { group, line }
}
export async function loadCity(
  canvas: HTMLCanvasElement,
  simple: boolean,
  tags: HTMLElement[],
  invalid: () => void,
  signal: AbortSignal,
) {
  const files = await Promise.all(
    ['district.json', ...models.map((m) => m[0] + '.bin')].map(async (path) => {
      const response = await fetch('./city/' + path, { signal })
      if (!response.ok) throw new Error(path)
      return response.arrayBuffer()
    }),
  )
  if (signal.aborted) return
  const renderer = new T.WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: 'low-power' })
  const scene = new T.Scene()
  const camera = new T.OrthographicCamera(-1, 1, 1, -1, 5, 6200)
  const controls = new OrbitControls(camera, canvas)
  controls.enablePan = false
  controls.enableZoom = false
  controls.enableDamping = false
  controls.minPolarAngle = 0.01
  controls.maxPolarAngle = 1.36
  controls.rotateSpeed = 0.65
  const aim = new T.Vector3(0, 38, 0)
  const city = structures(JSON.parse(new TextDecoder().decode(files[0])))
  scene.add(city, new T.HemisphereLight(0xe2ecff, 0x485780, 1.45))
  const sun = new T.DirectionalLight(0xffe3c7, 2.45)
  sun.position.set(-310, 480, 240)
  scene.add(sun)
  const blue = new T.DirectionalLight(0x89bfff, 2)
  blue.position.set(240, 120, -150)
  scene.add(blue)
  const landmarks = models.map((model, i) => sculpture(model, files[i + 1]))
  scene.add(...landmarks)
  const routes = paths.map((p) => createPath(p.points))
  routes.forEach((r) => scene.add(r.group))
  const cursor = new T.Mesh(new T.SphereGeometry(11, 14, 12), basic(0xfff9da))
  cursor.material.depthTest = false
  cursor.renderOrder = 51
  const flare = new T.Mesh(new T.SphereGeometry(27, 14, 12), glow(0xff7400, 0.48))
  flare.material.depthTest = false
  flare.renderOrder = 50
  const light = new T.PointLight(0xff6b0d, 27000, 165, 1.9)
  scene.add(cursor, light, flare)
  let width = 1,
    height = 1
  let state: View = { mode: 0, progress: 0, reset: -1, zoom: 1, focus: -1 }
  function draw() {
    const { mode, progress } = state
    const coords = paths[mode].points
    const v = routes[mode].line.getPoint(progress)
    cursor.position.copy(v)
    flare.position.copy(v)
    light.position.copy(v)
    light.position.y = 45
    const overview = state.focus < 0
    city.visible = cursor.visible = flare.visible = light.visible = overview
    landmarks.forEach((m, i) => {
      m.visible = overview || state.focus === i
    })
    routes.forEach(({ group }, i) => {
      group.visible = overview && i === mode
    })
    renderer.render(scene, camera)
    const pins = [point(coords[0], 130), point(coords.at(-1)!, 130), point(sites.Bitexco, 358)]
    tags.forEach((el, i) => {
      const a = pins[i].project(camera)
      const x = (a.x + 1) * width * 0.5,
        y = (1 - a.y) * height * 0.5
      el.style.left = Math.max(el.offsetWidth / 2 + 6, Math.min(width - el.offsetWidth / 2 - 6, x)) + 'px'
      el.style.top = Math.max(38, y) + 'px'
      el.hidden = !overview || Math.abs(a.x) > 0.97 || Math.abs(a.y) > 0.98 || (i === 2 && width < 630)
    })
  }
  function adjust() {
    width = canvas.clientWidth
    height = canvas.clientHeight
    if (!height || !width) return
    const model = models[state.focus]
    const span = model
      ? model[2] * Math.max(1.35, (1.45 * width) / height)
      : Math.max(1770, ((simple ? 1130 : 1300) * width) / height)
    camera.left = -span / 2
    camera.right = span / 2
    camera.top = (span * height) / width / 2
    camera.bottom = -camera.top
    camera.updateProjectionMatrix()
    renderer.setPixelRatio(Math.min(devicePixelRatio, width < 600 ? 1.3 : 1.65))
    renderer.setSize(width, height, false)
    draw()
  }
  controls.addEventListener('change', draw)
  const ro = new ResizeObserver(adjust)
  ro.observe(canvas)
  canvas.addEventListener('webglcontextlost', invalid)
  const dispose = () => {
    ro.disconnect()
    canvas.removeEventListener('webglcontextlost', invalid)
    controls.dispose()
    scene.traverse((o) => {
      if (o instanceof T.InstancedMesh) o.dispose()
      if (o instanceof T.Mesh || o instanceof T.Line) {
        o.geometry.dispose()
        o.material.dispose()
      }
    })
    renderer.dispose()
  }
  signal.addEventListener('abort', dispose, { once: true })
  return (next: View) => {
    const changed = next.focus !== state.focus
    const reset = changed || next.reset !== state.reset
    state = next
    if (reset) {
      const center = landmarks[next.focus]?.position ?? aim
      controls.target.copy(center)
      camera.position
        .copy(center)
        .add(next.focus < 0 ? new T.Vector3(-2090, 1550, 1390) : new T.Vector3(-1100, 850, 2400))
      controls.update()
    }
    if (camera.zoom !== next.zoom) {
      camera.zoom = next.zoom
      camera.updateProjectionMatrix()
    }
    if (changed || width === 1) adjust()
    else draw()
  }
}
