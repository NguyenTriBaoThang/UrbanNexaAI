import { useEffect, useMemo, useRef } from 'react'
import { divIcon, LineUtil, type LatLngTuple, type Map as LeafletMap } from 'leaflet'
import { MapContainer, Marker, useMap, useMapEvents } from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import { cellToBoundary, latLngToCell } from 'h3-js'
import { GoongTileLayer } from '../../../components/GoongTileLayer'
import type { Bucket, IndexedRoad, Point } from './h3Index'

export type Target = { center: LatLngTuple; zoom: number }
export type Layers = { grid: boolean; dots: boolean; roads: boolean; base: boolean }
export const home: Target = { center: [10.7755, 106.6996], zoom: 14 }
const marker = divIcon({ className: 'hx-drag', iconSize: [22, 22], iconAnchor: [11, 11] })

interface Props {
  supported: boolean
  dark: boolean
  en: boolean
  res: number
  layers: Layers
  target: Target
  buckets: Bucket[]
  points: Point[]
  roads: IndexedRoad[]
  focus: string
  selected: Point | IndexedRoad | null
  draft: LatLngTuple | null
  editing: boolean
  pick: (id: string) => void
  select: (p: Point | IndexedRoad) => void
  move: (pos: LatLngTuple) => void
  roadMode: boolean
}

function paint(map: LeafletMap, canvas: HTMLCanvasElement, state: Props, outlines: Map<string, LatLngTuple[]>) {
  const size = map.getSize()
  const scale = Math.min(2, window.devicePixelRatio || 1)
  canvas.width = size.x * scale
  canvas.height = size.y * scale
  const ctx = canvas.getContext('2d')!
  ctx.scale(scale, scale)
  const xy = (pos: LatLngTuple) => map.latLngToContainerPoint(pos)
  const stroke = (coords: LatLngTuple[], color: string, width: number, fill?: string) => {
    ctx.beginPath()
    coords.forEach((pos, i) => {
      const p = xy(pos)
      if (i) ctx.lineTo(p.x, p.y)
      else ctx.moveTo(p.x, p.y)
    })
    if (fill) {
      ctx.closePath()
      ctx.fillStyle = fill
      ctx.fill()
    }
    ctx.lineWidth = width
    ctx.strokeStyle = color
    ctx.stroke()
  }
  const peak = state.buckets[0]?.points || 1 // groupCells sorts by decreasing POI count
  const viewport = map.getBounds().pad(0.05)
  const west = viewport.getWest(), east = viewport.getEast(), north = viewport.getNorth(), south = viewport.getSouth()
  const labels: [number, number, number][] = []
  if (state.layers.grid) {
    for (const b of state.buckets) {
      const outline = outlines.get(b.id)!
      const first = xy(outline[0]), opposite = xy(outline[3])
      const mid = first.add(opposite).divideBy(2)
      const radius = mid.distanceTo(first)
      if (mid.x < -radius || mid.x > size.x + radius || mid.y < -radius || mid.y > size.y + radius) continue
      const weight = Math.sqrt(b.points / peak)
      const fill = b.points ? 'rgba(0, 148, 119,' + (0.10 + weight * 0.64) + ')' : 'rgba(133,149,164,0.06)'
      stroke(outline, state.dark ? '#66ddbd9e' : '#00665578', 1, fill)
      if (radius > 18 && b.points && map.getZoom() < 16) labels.push([mid.x, mid.y, b.points])
    }
  }
  const roadLine = (r: IndexedRoad, selected: boolean) => {
    if (r.coordinates.every(([x]) => x < west) || r.coordinates.every(([x]) => x > east)
      || r.coordinates.every(([,y]) => y < south) || r.coordinates.every(([,y]) => y > north)) return
    stroke(r.coordinates.map(([lon, lat]) => [lat, lon]), selected ? '#e96913' : state.dark ? '#b7cacf99' : '#4c677b65',
      selected ? 5 : r.kind === 'service' ? 1 : 1.75)
  }
  if (state.layers.roads) for (const r of state.roads) roadLine(r, false)
  const highlight = state.draft ? latLngToCell(state.draft[0], state.draft[1], state.res) : state.focus
  if (highlight) stroke(cellToBoundary(highlight), '#ed8118', 3, '#f3a02e26')
  for (const [x, y, count] of labels) {
    ctx.font = 'bold 13px system-ui'
    ctx.textAlign = 'center'
    ctx.lineWidth = 3
    ctx.strokeStyle = '#ffffffec'
    ctx.strokeText(String(count), x, y + 4)
    ctx.fillStyle = '#133832'
    ctx.fillText(String(count), x, y + 4)
  }
  function dot(p: Point, selected: boolean) {
    if (p.lon < west || p.lon > east || p.lat > north || p.lat < south) return
    const pos = xy([p.lat, p.lon])
    ctx.beginPath()
    ctx.arc(pos.x, pos.y, selected ? 8 : map.getZoom() >= 16 ? 4.5 : 2.5, 0, Math.PI * 2)
    ctx.fillStyle = selected ? '#d9500c' : p.origin === 'reference' ? '#6641bf' : '#005c55'
    ctx.fill()
    ctx.strokeStyle = 'white'
    ctx.lineWidth = selected ? 3 : 1
    ctx.stroke()
  }
  if (state.layers.dots && (map.getZoom() >= 15 || state.points.length < 400 || !state.layers.grid)) {
    for (const p of state.points) dot(p, false)
  }
  if (state.selected && !state.editing) {
    if ('cell' in state.selected) dot(state.selected, true)
    else roadLine(state.selected, true)
  }
}

function Overlay(props: Props) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const map = useMap()
  const outlines = useMemo(() => new Map(props.buckets.map(b => [b.id, cellToBoundary(b.id)])), [props.buckets])
  const frame = useRef(0)
  const schedule = () => {
    if (!frame.current) frame.current = requestAnimationFrame(() => {
      frame.current = 0
      if (canvas.current) paint(map, canvas.current, props, outlines)
    })
  }
  useMapEvents({
    move: schedule, resize: schedule, zoomend: schedule,
    click(e) {
      const { lat, lng } = e.latlng.wrap()
      if (props.editing) return props.move([lat, lng])
      let best = 10
      let hit: Point | IndexedRoad | null = null
      if (props.roadMode && props.layers.roads) {
        for (const road of props.roads) {
          let prev
          for (const [x, y] of road.coordinates) {
            const next = map.latLngToContainerPoint([y, x])
            if (prev) {
              const d = LineUtil.pointToSegmentDistance(e.containerPoint, prev, next)
              if (d < best) { hit = road; best = d }
            }
            prev = next
          }
        }
      } else if (props.layers.dots && (map.getZoom() >= 15 || props.points.length < 400 || !props.layers.grid)) {
        for (const p of props.points) {
          const d = e.containerPoint.distanceTo(map.latLngToContainerPoint([p.lat, p.lon]))
          if (d < best) { hit = p; best = d }
        }
      }
      if (hit) props.select(hit)
      else props.pick(latLngToCell(lat, lng, props.res))
    },
  })
  useEffect(() => {
    const observer = new ResizeObserver(() => map.invalidateSize({ animate: false }))
    observer.observe(map.getContainer())
    return () => observer.disconnect()
  }, [map])
  useEffect(() => {
    map.setView(props.target.center, props.target.zoom, { animate: false })
  }, [map, props.target])
  useEffect(() => {
    schedule()
    return () => { cancelAnimationFrame(frame.current); frame.current = 0 }
  })
  return <>
    <canvas ref={canvas} aria-hidden="true" className="hx-overlay" />
    {props.draft && <Marker icon={marker} position={props.draft} draggable title={props.en ? 'Move POI' : 'Kéo vị trí POI'}
      eventHandlers={{ dragend(e) {
        const loc = e.target.getLatLng().wrap()
        props.move([loc.lat, loc.lng])
      } }} />}
  </>
}

export function WorkspaceMap(props: Props) {
  const { supported } = props
  return <div className="hx-map">
    <MapContainer center={home.center} zoom={home.zoom} minZoom={5} maxZoom={20} zoomAnimation={false}
      attributionControl={true} scrollWheelZoom={false} zoomControl={true} preferCanvas>
      {props.layers.base && supported && <GoongTileLayer styleKey={props.dark ? 'dark' : 'streets'} />}
      <Overlay {...props} />
    </MapContainer>
    {!supported && <span className="hx-fallback">{props.en ? '2D mode · WebGL unavailable' : 'Chế độ 2D · thiếu WebGL'}</span>}
  </div>
}
