import { useState, type FormEvent } from 'react'
import { isAxiosError } from 'axios'
import { latLngToCell } from 'h3-js'
import { Redo2, Save, Undo2, X } from 'lucide-react'
import type { LatLngTuple } from 'leaflet'
import { adminGeoCatalogApi } from '../../../lib/adminGeoCatalog'
import { PLACE_CATEGORIES } from '../../../lib/catalog'
import { normalize, osmUrl, type CatalogPlace, type Point } from './h3Index'

export const categories: Record<string, string> = {
  landmark: 'Landmark', history: 'Historical site', museum: 'Museum', market: 'Market', religious: 'Religious site',
  park: 'Park', food: 'Food', craft: 'Workshop', other: 'Other', 'an-uong': 'Dining', cafe: 'Café',
  'tham-quan': 'Attraction', 'giai-tri': 'Leisure', 'cho-o': 'Accommodation', culture: 'Culture',
  handicraft: 'Handicrafts', nature: 'Nature', relaxation: 'Relaxation',
}
export function categoryName(key: string, en: boolean) {
  return (en ? categories : PLACE_CATEGORIES)[key] || key
}

type Coords = [string, string]
export interface Edit {
  point: Point | null
  positions: Coords[]
  cursor: number
}
export function coordinates(edit: Edit | null): LatLngTuple | null {
  if (!edit) return null
  const [a, b] = edit.positions[edit.cursor]
  const lat = Number(a), lon = Number(b)
  if (!a.trim() || !b.trim() || !(lat >= -85 && lat <= 85 && lon >= -180 && lon <= 180)) return null
  return [lat, lon]
}
export function moved(edit: Edit, position: Coords): Edit {
  const positions = [...edit.positions.slice(0, edit.cursor + 1), position].slice(-51)
  return { ...edit, positions, cursor: positions.length - 1 }
}

interface Props {
  en: boolean
  res: number
  edit: Edit
  catalog: CatalogPlace[]
  change: (edit: Edit | null) => void
  saved: (id: string, version: number) => void
  locate: (pos: LatLngTuple) => void
}
export function DraftPanel({ en, res, edit, change, saved, locate, catalog }: Props) {
  const p = edit.point
  const existing = p?.origin === 'catalog' ? p : null
  const [name, setName] = useState(p?.name || '')
  const [address, setAddress] = useState(p?.address || '')
  const [hours, setHours] = useState(p?.hours || '')
  const [category, setCategory] = useState(p?.category || 'other')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const pos = coordinates(edit)
  const [lat, lon] = edit.positions[edit.cursor]
  const id = pos && latLngToCell(pos[0], pos[1], res)
  const similar = !existing && pos && name.trim() && catalog.find(c =>
    Math.hypot(c.lat - pos[0], c.lon - pos[1]) < 0.001 && normalize(c.name) === normalize(name))
  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!pos || busy || !name.trim()) return
    setBusy(true)
    setError('')
    try {
      const result = await adminGeoCatalogApi.saveDraft({
        poi_id: existing?.id, expected_revision: existing?.revision,
        name: name.trim(), category, address: address.trim(), latitude: pos[0], longitude: pos[1],
        opening_hours: hours.trim() || null,
        ...(p?.origin === 'reference' ? {
          source_url: osmUrl(p.id), source_attribution: '© OpenStreetMap contributors · ODbL 1.0',
        } : {}),
        reason: 'H3 R' + res + ' · ' + id + (p?.origin === 'reference' ? ' · ' + p.id : ''),
      })
      saved(result.poi_id, result.draft_version_number)
    } catch (err) {
      setError(isAxiosError(err) && err.response?.status === 409
        ? en ? 'Already imported or changed. Reload the catalog to compare.' : 'Điểm đã được nhập hoặc thay đổi. Tải lại danh mục để đối chiếu.'
        : en ? 'Could not save. Check the fields and your permissions.' : 'Không lưu được. Kiểm tra dữ liệu và quyền của bạn.')
      setBusy(false)
    }
  }
  return <form className="hx-edit" onSubmit={submit}>
    <div className="hx-row">
      <strong>{existing ? en ? 'Edit POI' : 'Chỉnh sửa POI' : en ? 'Create POI draft' : 'Tạo bản nháp POI'}</strong>
      <button type="button" disabled={busy} onClick={() => change(null)} aria-label={en ? 'Cancel' : 'Hủy'}><X size={16}/></button>
    </div>
    <p>{en ? 'Click the map or drag the orange pin. Only a draft will be saved.' : 'Bấm bản đồ hoặc kéo chốt cam để đặt vị trí. Thay đổi chỉ lưu trong bản nháp.'}</p>
    <label>{en ? 'Place name' : 'Tên địa điểm'}<input required maxLength={180} value={name} onChange={e => setName(e.target.value)} /></label>
    <label>{en ? 'Category' : 'Danh mục'}
      <select value={category} onChange={e => setCategory(e.target.value)}>
        {[...new Set([category, ...Object.keys(PLACE_CATEGORIES)])].map(k => <option key={k} value={k}>{categoryName(k, en)}</option>)}
      </select>
    </label>
    <label>{en ? 'Address' : 'Địa chỉ'}<input value={address} maxLength={300} onChange={e => setAddress(e.target.value)}/></label>
    <label>{en ? 'Opening hours' : 'Giờ hoạt động'}<input value={hours} maxLength={200} onChange={e => setHours(e.target.value)}/></label>
    <div className="hx-pair">
      <label>{en ? 'Latitude' : 'Vĩ độ'}<input inputMode="decimal" value={lat} onChange={e => change(moved(edit, [e.target.value, lon]))}/></label>
      <label>{en ? 'Longitude' : 'Kinh độ'}<input inputMode="decimal" value={lon} onChange={e => change(moved(edit, [lat, e.target.value]))}/></label>
    </div>
    <div className="hx-row">
      <button type="button" disabled={!edit.cursor} onClick={() => change({ ...edit, cursor: edit.cursor - 1 })} aria-label={en ? 'Undo position' : 'Hoàn tác vị trí'}><Undo2 size={16}/></button>
      <button type="button" disabled={edit.cursor === edit.positions.length - 1} onClick={() => change({ ...edit, cursor: edit.cursor + 1 })} aria-label={en ? 'Redo position' : 'Làm lại vị trí'}><Redo2 size={16}/></button>
      <button type="button" disabled={!pos} onClick={() => pos && locate(pos)}>{en ? 'Locate' : 'Định vị'}</button>
      <code>{id || (en ? 'Check coordinates' : 'Kiểm tra tọa độ')}</code>
    </div>
    {similar && <p className="hx-warn">{en ? 'Similar nearby place' : 'Có điểm cùng tên ở gần'} · {similar.name} · {similar.address}</p>}
    {error && <p role="alert" className="hx-warn">{error}</p>}
    <button type="submit" className="hx-primary" disabled={busy || !pos || !name.trim()}>
      <Save size={15}/>{en ? 'Save draft' : 'Lưu bản nháp'}
    </button>
  </form>
}
