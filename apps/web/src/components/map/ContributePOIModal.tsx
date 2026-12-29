import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { CircleMarker, MapContainer, Polyline, Tooltip, useMap, useMapEvents } from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import { CheckCircle2, Compass, LocateFixed, MapPin, Navigation, PlusCircle, Sparkles, X } from 'lucide-react'
import { api } from '../../api/client'
import { GoongTileLayer } from './GoongTileLayer'

const CATEGORY_L2_OPTIONS = [
  'Nhà hàng',
  'Quán cà phê',
  'Di sản & Văn hóa',
  'Khách sạn & Lưu trú',
  'Mua sắm',
  'Thiên nhiên & Công viên',
  'Thư giãn & Giải trí',
  'Làng nghề & Thủ công',
  'Đời sống địa phương',
]

interface ContributePOIModalProps {
  open: boolean
  onClose: () => void
  initialCenter?: [number, number]
  onSubmitted?: (ingestId: string) => void
}

interface SubmitResult {
  ingest_id: string
  place_name_vi: string
  possible_duplicate?: { poi_id: string; name: string; distance_m: number; similarity: number } | null
}

function PickerMapEvents({
  pinMode,
  onPickPoi,
  onPickEntrance,
}: {
  pinMode: 'poi' | 'entrance'
  onPickPoi: (lat: number, lng: number) => void
  onPickEntrance: (lat: number, lng: number) => void
}) {
  useMapEvents({
    click(e) {
      const lat = Number(e.latlng.lat.toFixed(6))
      const lng = Number(e.latlng.lng.toFixed(6))
      if (pinMode === 'entrance') {
        onPickEntrance(lat, lng)
      } else {
        onPickPoi(lat, lng)
      }
    },
  })
  return null
}

function RecenterHelper({ target }: { target: { lat: number; lng: number; tick: number } | null }) {
  const map = useMap()
  useEffect(() => {
    const id = window.setTimeout(() => map.invalidateSize(), 120)
    return () => window.clearTimeout(id)
  }, [map])
  useEffect(() => {
    if (!target) return
    map.flyTo([target.lat, target.lng], Math.max(map.getZoom(), 16), { duration: 0.45 })
  }, [map, target])
  return null
}

export function ContributePOIModal({
  open,
  onClose,
  initialCenter = [10.7765, 106.6995],
  onSubmitted,
}: ContributePOIModalProps) {
  const [placeName, setPlaceName] = useState('')
  const [categoryL2, setCategoryL2] = useState(CATEGORY_L2_OPTIONS[0])
  const [mainOrAlley, setMainOrAlley] = useState<'mainstreet' | 'alley'>('mainstreet')
  const [houseNumber, setHouseNumber] = useState('')
  const [alleyName, setAlleyName] = useState('')
  const [mainStreet, setMainStreet] = useState('')
  const [area, setArea] = useState('')
  const [streetArea2025, setStreetArea2025] = useState('')
  const [shortAddressOverride, setShortAddressOverride] = useState('')
  const [latitude, setLatitude] = useState(initialCenter[0].toFixed(6))
  const [longitude, setLongitude] = useState(initialCenter[1].toFixed(6))
  const [entranceLat, setEntranceLat] = useState('')
  const [entranceLng, setEntranceLng] = useState('')
  const [pinMode, setPinMode] = useState<'poi' | 'entrance'>('poi')
  const [openingHours, setOpeningHours] = useState('')
  const [description, setDescription] = useState('')
  const [sourceUrl, setSourceUrl] = useState('')
  const [contributorName, setContributorName] = useState('')
  const [showExtra, setShowExtra] = useState(false)
  const [mapJump, setMapJump] = useState<{ lat: number; lng: number; tick: number } | null>(null)

  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState<SubmitResult | null>(null)

  const autoShortAddress = useMemo(() => {
    return [houseNumber.trim(), mainOrAlley === 'alley' ? alleyName.trim() : '', mainStreet.trim()]
      .filter(Boolean)
      .join(' ')
  }, [houseNumber, alleyName, mainStreet, mainOrAlley])

  const effectiveShortAddress = shortAddressOverride || autoShortAddress

  const parsedLat = Number(latitude)
  const parsedLng = Number(longitude)
  const hasValidPoiCoords = Number.isFinite(parsedLat) && Number.isFinite(parsedLng)
  const parsedEntLat = entranceLat.trim() ? Number(entranceLat) : NaN
  const parsedEntLng = entranceLng.trim() ? Number(entranceLng) : NaN
  const hasValidEntCoords = Number.isFinite(parsedEntLat) && Number.isFinite(parsedEntLng)

  useEffect(() => {
    if (!open) return
    setLatitude(initialCenter[0].toFixed(6))
    setLongitude(initialCenter[1].toFixed(6))
    setMapJump({ lat: initialCenter[0], lng: initialCenter[1], tick: Date.now() })
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, initialCenter, onClose])

  if (!open) return null

  const resetForm = () => {
    setPlaceName('')
    setCategoryL2(CATEGORY_L2_OPTIONS[0])
    setMainOrAlley('mainstreet')
    setHouseNumber('')
    setAlleyName('')
    setMainStreet('')
    setArea('')
    setStreetArea2025('')
    setShortAddressOverride('')
    setEntranceLat('')
    setEntranceLng('')
    setPinMode('poi')
    setOpeningHours('')
    setDescription('')
    setSourceUrl('')
    setError('')
    setResult(null)
  }

  const locateMe = () => {
    if (!navigator.geolocation) {
      setError('Trình duyệt không hỗ trợ định vị GPS.')
      return
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const lat = Number(pos.coords.latitude.toFixed(6))
        const lng = Number(pos.coords.longitude.toFixed(6))
        setLatitude(lat.toFixed(6))
        setLongitude(lng.toFixed(6))
        setMapJump({ lat, lng, tick: Date.now() })
        setError('')
      },
      () => setError('Không lấy được vị trí GPS hiện tại. Bạn có thể bấm trực tiếp trên bản đồ.'),
      { enableHighAccuracy: true, timeout: 8000 },
    )
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    if (!placeName.trim()) {
      setError('Vui lòng nhập Tên địa điểm.')
      return
    }
    if (!mainStreet.trim()) {
      setError('Vui lòng nhập Tên đường chính.')
      return
    }
    if (!hasValidPoiCoords || parsedLat < -90 || parsedLat > 90 || parsedLng < -180 || parsedLng > 180) {
      setError('Vĩ độ / Kinh độ không hợp lệ. Vui lòng chấm ghim trực tiếp trên bản đồ.')
      return
    }

    setSubmitting(true)
    try {
      const { data } = await api.post<{
        contribution: { ingest_id: string; record: { place_name_vi: string } }
        possible_duplicate?: SubmitResult['possible_duplicate']
      }>('/poi-contributions', {
        place_name_vi: placeName.trim(),
        place_category_l2: categoryL2,
        main_or_alley: mainOrAlley,
        house_number: houseNumber.trim(),
        street_alley_name: mainOrAlley === 'alley' ? alleyName.trim() : '',
        main_street: mainStreet.trim(),
        area: area.trim(),
        street_area_vi_post2025: streetArea2025.trim(),
        address_short_vi: effectiveShortAddress.trim(),
        latitude: parsedLat,
        longitude: parsedLng,
        entrance_lat: hasValidEntCoords ? parsedEntLat : null,
        entrance_lng: hasValidEntCoords ? parsedEntLng : null,
        opening_hours: openingHours.trim(),
        description: description.trim(),
        source_url: sourceUrl.trim(),
        contributor_name: contributorName.trim(),
      })
      const ingestId = data.contribution.ingest_id
      setResult({
        ingest_id: ingestId,
        place_name_vi: data.contribution.record.place_name_vi,
        possible_duplicate: data.possible_duplicate,
      })
      onSubmitted?.(ingestId)
    } catch (err: unknown) {
      const error = (err as { response?: { data?: { error?: { code?: string; message?: string } } } })?.response?.data?.error
      setError(
        error?.code === 'CONTRIBUTION_LIMIT' && error.message ? error.message
          : error?.code === 'VALIDATION_ERROR' ? 'Dữ liệu chưa hợp lệ, vui lòng kiểm tra lại các trường bắt buộc.'
            : 'Không gửi được đóng góp địa điểm. Vui lòng thử lại.',
      )
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div
      className="fixed inset-0 z-[1500] flex items-center justify-center bg-black/55 p-3 sm:p-5 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="Đóng góp địa điểm mới"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose()
      }}
    >
      <div className="relative flex max-h-[92vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-line bg-sheet text-ink shadow-2xl">
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-line bg-paper px-5 py-4">
          <div>
            <div className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-muted">
              <Sparkles size={13} aria-hidden="true" />
              Đóng góp cộng đồng · Lưu SQL Staging → Admin Verify qua Sheet
            </div>
            <h2 className="mt-0.5 text-lg font-bold text-ink">Đóng góp địa điểm mới (POI)</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-line bg-sheet p-1.5 text-muted hover:text-ink"
            aria-label="Đóng hộp thoại"
          >
            <X size={18} />
          </button>
        </div>

        {/* Body */}
        {result ? (
          <div className="flex flex-col items-center justify-center gap-4 px-6 py-12 text-center">
            <div className="flex h-14 w-14 items-center justify-center rounded-full bg-emerald-500/15 text-emerald-600">
              <CheckCircle2 size={32} />
            </div>
            <div>
              <h3 className="text-lg font-bold text-ink">Đã tiếp nhận đóng góp địa điểm!</h3>
              <p className="mt-1 max-w-lg text-sm text-muted">
                Địa điểm <strong className="text-ink">{result.place_name_vi}</strong> đã được lưu vào hàng đợi kiểm duyệt
                với mã <code className="rounded bg-paper px-1.5 py-0.5 font-mono text-xs">{result.ingest_id}</code>.
                Admin sẽ xuất Sheet (Excel/Google Sheets) kiểm tra tọa độ và địa chỉ trước khi đưa lên bản đồ chính thức.
              </p>
              {result.possible_duplicate && (
                <div className="mx-auto mt-3 max-w-lg rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-2.5 text-xs text-ink">
                  <strong>Lưu ý trùng lặp tiềm năng:</strong> Hệ thống phát hiện địa điểm gần giống{' '}
                  <strong>{result.possible_duplicate.name}</strong> cách {result.possible_duplicate.distance_m} m — Admin sẽ đối chiếu khi duyệt.
                </div>
              )}
            </div>
            <div className="flex flex-wrap items-center justify-center gap-2 pt-2">
              <button
                type="button"
                onClick={resetForm}
                className="inline-flex items-center gap-1.5 rounded-xl bg-plate px-4 py-2 text-sm font-semibold text-plate-ink shadow hover:opacity-95"
              >
                <PlusCircle size={16} />
                Đóng góp địa điểm khác
              </button>
              <button
                type="button"
                onClick={onClose}
                className="rounded-xl border border-line bg-paper px-4 py-2 text-sm font-semibold text-ink hover:bg-sheet"
              >
                Quay lại bản đồ
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="grid flex-1 grid-cols-1 overflow-y-auto lg:grid-cols-12">
            {/* Left: Goong Map Coordinate Picker */}
            <div className="flex flex-col gap-2.5 border-b border-line bg-paper/60 p-4 lg:col-span-5 lg:border-b-0 lg:border-r">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-bold uppercase tracking-wide text-muted">
                  Chấm tọa độ trên bản đồ Goong
                </span>
                <button
                  type="button"
                  onClick={locateMe}
                  className="inline-flex items-center gap-1 rounded-lg border border-line bg-sheet px-2.5 py-1 text-xs font-semibold text-ink hover:bg-paper"
                >
                  <LocateFixed size={13} />
                  Vị trí của tôi
                </button>
              </div>

              <div className="grid grid-cols-2 gap-1.5 text-xs">
                <button
                  type="button"
                  onClick={() => setPinMode('poi')}
                  className={`inline-flex items-center justify-center gap-1.5 rounded-lg border px-2.5 py-1.5 font-semibold transition ${
                    pinMode === 'poi'
                      ? 'border-plate bg-plate text-plate-ink'
                      : 'border-line bg-sheet text-ink hover:bg-paper'
                  }`}
                >
                  <MapPin size={13} />
                  Ghim vị trí quán
                </button>
                <button
                  type="button"
                  onClick={() => setPinMode('entrance')}
                  className={`inline-flex items-center justify-center gap-1.5 rounded-lg border px-2.5 py-1.5 font-semibold transition ${
                    pinMode === 'entrance'
                      ? 'border-emerald-600 bg-emerald-600 text-white'
                      : 'border-line bg-sheet text-ink hover:bg-paper'
                  }`}
                >
                  <Navigation size={13} />
                  Ghim đầu hẻm / cổng
                </button>
              </div>

              <div className="relative h-64 w-full overflow-hidden rounded-xl border border-line lg:h-80">
                <MapContainer
                  center={[hasValidPoiCoords ? parsedLat : initialCenter[0], hasValidPoiCoords ? parsedLng : initialCenter[1]]}
                  zoom={16}
                  style={{ width: '100%', height: '100%' }}
                >
                  <GoongTileLayer styleKey="streets" />
                  <PickerMapEvents
                    pinMode={pinMode}
                    onPickPoi={(lat, lng) => {
                      setLatitude(lat.toFixed(6))
                      setLongitude(lng.toFixed(6))
                    }}
                    onPickEntrance={(lat, lng) => {
                      setEntranceLat(lat.toFixed(6))
                      setEntranceLng(lng.toFixed(6))
                    }}
                  />
                  <RecenterHelper target={mapJump} />
                  {hasValidPoiCoords && (
                    <CircleMarker
                      center={[parsedLat, parsedLng]}
                      radius={9}
                      pathOptions={{ color: '#ffffff', weight: 2.5, fillColor: '#0f766e', fillOpacity: 0.95 }}
                    >
                      <Tooltip permanent direction="top" offset={[0, -8]}>
                        Vị trí quán
                      </Tooltip>
                    </CircleMarker>
                  )}
                  {hasValidEntCoords && (
                    <CircleMarker
                      center={[parsedEntLat, parsedEntLng]}
                      radius={8}
                      pathOptions={{ color: '#ffffff', weight: 2, fillColor: '#16a34a', fillOpacity: 0.95 }}
                    >
                      <Tooltip permanent direction="bottom" offset={[0, 8]}>
                        Đầu hẻm / Cổng vào
                      </Tooltip>
                    </CircleMarker>
                  )}
                  {hasValidPoiCoords && hasValidEntCoords && (
                    <Polyline
                      positions={[
                        [parsedEntLat, parsedEntLng],
                        [parsedLat, parsedLng],
                      ]}
                      pathOptions={{ color: '#16a34a', weight: 3, dashArray: '6 5' }}
                    />
                  )}
                </MapContainer>
              </div>

              <p className="text-xs leading-relaxed text-muted">
                {pinMode === 'poi'
                  ? 'Bấm lên bản đồ để đặt ghim đúng vị trí cửa quán (đúng bên vỉa hè).'
                  : 'Bấm ra mặt đường lớn ngay đầu hẻm / cổng chính để Goong dẫn đường không bị snap nhầm ra đường sau nhà.'}
              </p>

              <div className="grid grid-cols-2 gap-2">
                <label className="text-xs">
                  <span className="mb-1 block font-semibold text-ink">Vĩ độ (Latitude) *</span>
                  <input
                    type="number"
                    step="any"
                    required
                    value={latitude}
                    onChange={(e) => setLatitude(e.target.value)}
                    className="w-full rounded-lg border border-line bg-sheet px-2.5 py-1.5 font-mono text-xs text-ink"
                  />
                </label>
                <label className="text-xs">
                  <span className="mb-1 block font-semibold text-ink">Kinh độ (Longitude) *</span>
                  <input
                    type="number"
                    step="any"
                    required
                    value={longitude}
                    onChange={(e) => setLongitude(e.target.value)}
                    className="w-full rounded-lg border border-line bg-sheet px-2.5 py-1.5 font-mono text-xs text-ink"
                  />
                </label>
              </div>

              {(mainOrAlley === 'alley' || hasValidEntCoords) && (
                <div className="rounded-xl border border-emerald-600/30 bg-emerald-600/5 p-2.5">
                  <div className="mb-1.5 flex items-center justify-between text-xs">
                    <span className="font-semibold text-emerald-700 dark:text-emerald-400">
                      Tọa độ Đầu hẻm / Cổng vào (tùy chọn)
                    </span>
                    {hasValidEntCoords && (
                      <button
                        type="button"
                        onClick={() => {
                          setEntranceLat('')
                          setEntranceLng('')
                        }}
                        className="text-[11px] font-medium text-muted underline hover:text-ink"
                      >
                        Xóa ghim cổng
                      </button>
                    )}
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      type="number"
                      step="any"
                      placeholder="Vĩ độ cổng"
                      value={entranceLat}
                      onChange={(e) => setEntranceLat(e.target.value)}
                      className="w-full rounded-lg border border-line bg-sheet px-2 py-1 font-mono text-xs text-ink"
                    />
                    <input
                      type="number"
                      step="any"
                      placeholder="Kinh độ cổng"
                      value={entranceLng}
                      onChange={(e) => setEntranceLng(e.target.value)}
                      className="w-full rounded-lg border border-line bg-sheet px-2 py-1 font-mono text-xs text-ink"
                    />
                  </div>
                </div>
              )}
            </div>

            {/* Right: Vietnamese POI Form Fields */}
            <div className="flex flex-col gap-3 p-5 lg:col-span-7">
              {error && (
                <div role="alert" className="rounded-xl border border-red-500/40 bg-red-500/10 px-3.5 py-2.5 text-xs font-medium text-red-700 dark:text-red-300">
                  {error}
                </div>
              )}

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <label className="sm:col-span-2 text-xs">
                  <span className="mb-1 block font-semibold text-ink">Tên địa điểm *</span>
                  <input
                    type="text"
                    required
                    value={placeName}
                    onChange={(e) => setPlaceName(e.target.value)}
                    placeholder="Ví dụ: Quán Cơm Văn Phòng Bún Lẩu, Ka Coffee - Mễ Trì…"
                    className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink"
                  />
                </label>

                <label className="text-xs">
                  <span className="mb-1 block font-semibold text-ink">Loại địa điểm *</span>
                  <select
                    value={categoryL2}
                    onChange={(e) => setCategoryL2(e.target.value)}
                    className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink"
                  >
                    {CATEGORY_L2_OPTIONS.map((opt) => (
                      <option key={opt} value={opt}>
                        {opt}
                      </option>
                    ))}
                  </select>
                </label>

                <div className="text-xs">
                  <span className="mb-1 block font-semibold text-ink">Vị trí mặt đường *</span>
                  <div className="grid grid-cols-2 gap-1.5">
                    <button
                      type="button"
                      onClick={() => {
                        setMainOrAlley('mainstreet')
                        setPinMode('poi')
                      }}
                      className={`rounded-lg border px-2.5 py-2 text-xs font-semibold transition ${
                        mainOrAlley === 'mainstreet'
                          ? 'border-plate bg-plate text-plate-ink'
                          : 'border-line bg-paper text-ink hover:bg-sheet'
                      }`}
                    >
                      Mặt tiền đường
                    </button>
                    <button
                      type="button"
                      onClick={() => setMainOrAlley('alley')}
                      className={`rounded-lg border px-2.5 py-2 text-xs font-semibold transition ${
                        mainOrAlley === 'alley'
                          ? 'border-plate bg-plate text-plate-ink'
                          : 'border-line bg-paper text-ink hover:bg-sheet'
                      }`}
                    >
                      Trong hẻm / ngách
                    </button>
                  </div>
                </div>

                <label className="text-xs">
                  <span className="mb-1 block font-semibold text-ink">Số nhà</span>
                  <input
                    type="text"
                    value={houseNumber}
                    onChange={(e) => setHouseNumber(e.target.value)}
                    placeholder="Ví dụ: 7, 112, 45/12…"
                    className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink"
                  />
                </label>

                <label className="text-xs">
                  <span className="mb-1 block font-semibold text-ink">Tên đường chính *</span>
                  <input
                    type="text"
                    required
                    value={mainStreet}
                    onChange={(e) => setMainStreet(e.target.value)}
                    placeholder="Ví dụ: Lưu Hữu Phước, Đồng Khởi…"
                    className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink"
                  />
                </label>

                {mainOrAlley === 'alley' && (
                  <label className="sm:col-span-2 text-xs">
                    <span className="mb-1 block font-semibold text-ink">Tên hẻm / ngách</span>
                    <input
                      type="text"
                      value={alleyName}
                      onChange={(e) => setAlleyName(e.target.value)}
                      placeholder="Ví dụ: Hẻm 158, Ngách 24/3…"
                      className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink"
                    />
                  </label>
                )}

                <label className="text-xs">
                  <span className="mb-1 block font-semibold text-ink">Phường / Xã / Tỉnh (sau sáp nhập 2025)</span>
                  <input
                    type="text"
                    value={streetArea2025}
                    onChange={(e) => setStreetArea2025(e.target.value)}
                    placeholder="Ví dụ: Phường Sài Gòn, TP.HCM"
                    className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink"
                  />
                </label>

                <label className="text-xs">
                  <span className="mb-1 block font-semibold text-ink">Khu vực / Tòa nhà gần đó</span>
                  <input
                    type="text"
                    value={area}
                    onChange={(e) => setArea(e.target.value)}
                    placeholder="Ví dụ: Tasco tower, Công xã Paris…"
                    className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink"
                  />
                </label>

                <label className="sm:col-span-2 text-xs">
                  <span className="mb-1 block font-semibold text-ink">Địa chỉ rút gọn (tự động ghép — có thể sửa)</span>
                  <input
                    type="text"
                    value={effectiveShortAddress}
                    onChange={(e) => setShortAddressOverride(e.target.value)}
                    placeholder="Ví dụ: 7 Lưu Hữu Phước"
                    className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink"
                  />
                </label>
              </div>

              <div className="pt-1">
                <button
                  type="button"
                  onClick={() => setShowExtra((v) => !v)}
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-muted hover:text-ink"
                >
                  <Compass size={13} />
                  {showExtra ? 'Ẩn thông tin bổ sung' : 'Thêm giờ mở cửa, mô tả & tên người đóng góp (tùy chọn)'}
                </button>
              </div>

              {showExtra && (
                <div className="grid grid-cols-1 gap-3 rounded-xl border border-line bg-paper/50 p-3 sm:grid-cols-2">
                  <label className="text-xs">
                    <span className="mb-1 block font-semibold text-ink">Giờ mở cửa</span>
                    <input
                      type="text"
                      value={openingHours}
                      onChange={(e) => setOpeningHours(e.target.value)}
                      placeholder="Ví dụ: 07:00 - 22:00"
                      className="w-full rounded-lg border border-line bg-sheet px-3 py-1.5 text-xs text-ink"
                    />
                  </label>
                  <label className="text-xs">
                    <span className="mb-1 block font-semibold text-ink">Tên người đóng góp</span>
                    <input
                      type="text"
                      value={contributorName}
                      onChange={(e) => setContributorName(e.target.value)}
                      placeholder="Tên hoặc biệt danh của bạn"
                      className="w-full rounded-lg border border-line bg-sheet px-3 py-1.5 text-xs text-ink"
                    />
                  </label>
                  <label className="sm:col-span-2 text-xs">
                    <span className="mb-1 block font-semibold text-ink">Liên kết nguồn (Website / Facebook / Maps)</span>
                    <input
                      type="url"
                      value={sourceUrl}
                      onChange={(e) => setSourceUrl(e.target.value)}
                      placeholder="https://…"
                      className="w-full rounded-lg border border-line bg-sheet px-3 py-1.5 text-xs text-ink"
                    />
                  </label>
                  <label className="sm:col-span-2 text-xs">
                    <span className="mb-1 block font-semibold text-ink">Mô tả ngắn / Ghi chú thực địa</span>
                    <textarea
                      rows={2}
                      value={description}
                      onChange={(e) => setDescription(e.target.value)}
                      placeholder="Món nổi bật, chỗ gửi xe, lưu ý vào hẻm…"
                      className="w-full rounded-lg border border-line bg-sheet px-3 py-1.5 text-xs text-ink"
                    />
                  </label>
                </div>
              )}

              <div className="mt-auto flex flex-wrap items-center justify-end gap-2 border-t border-line pt-4">
                <button
                  type="button"
                  onClick={onClose}
                  className="rounded-xl border border-line bg-paper px-4 py-2 text-sm font-semibold text-ink hover:bg-sheet"
                >
                  Hủy
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-plate px-5 py-2 text-sm font-bold text-plate-ink shadow hover:opacity-95 disabled:opacity-60"
                >
                  <PlusCircle size={16} />
                  {submitting ? 'Đang gửi…' : 'Gửi đóng góp để Admin duyệt'}
                </button>
              </div>
            </div>
          </form>
        )}
      </div>
    </div>
  )
}
