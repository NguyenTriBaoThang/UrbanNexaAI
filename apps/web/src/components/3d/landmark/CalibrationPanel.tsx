import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, Compass, Crosshair, Maximize2, Move, RotateCcw, RotateCw, Save } from 'lucide-react'
import type { ReactNode } from 'react'
import type { ModelCalibration } from './types'

export type GizmoMode = 'translate' | 'rotate' | 'scale'
export type PanelStatus = { kind: 'success' | 'error' | 'info'; text: string } | null

interface Props {
  calibration: ModelCalibration
  mode: GizmoMode
  dirty: boolean
  saving: boolean
  status: PanelStatus
  nudgeStep: number
  onModeChange: (mode: GizmoMode) => void
  onNudgeStepChange: (meters: number) => void
  onNudge: (eastM: number, northM: number) => void
  onChange: (patch: Partial<ModelCalibration>) => void
  onSnapToReference: () => void
  onSave: () => void
  onRevert: () => void
}

const MODES: Array<{ key: GizmoMode; label: string; Icon: typeof Move }> = [
  { key: 'translate', label: 'Di chuyển', Icon: Move },
  { key: 'rotate', label: 'Xoay', Icon: RotateCw },
  { key: 'scale', label: 'Kích thước', Icon: Maximize2 },
]

const STATUS_STYLE = {
  success: 'bg-paper border-accent text-accent',
  error: 'bg-paper border-bad text-bad',
  info: 'bg-paper border-line text-ink',
}

function toNumber(raw: string, fallback: number): number {
  const value = Number.parseFloat(raw)
  return Number.isFinite(value) ? value : fallback
}

export function CalibrationPanel(props: Props) {
  const { calibration: c, mode, dirty, saving, status, nudgeStep } = props
  const btn = 'px-2 py-1 bg-paper hover:bg-paper rounded text-ink font-bold transition-colors'

  return (
    <div className="absolute bottom-4 right-4 z-20 w-80 sm:w-96 max-h-[78vh] overflow-y-auto bg-sheet border border-line  p-4 rounded-2xl shadow-2xl text-ink text-xs">
      <div className="flex items-center justify-between pb-3 mb-3 border-b border-line">
        <div className="flex items-center gap-2">
          <Compass size={18} className="text-warn" />
          <strong className="text-sm font-bold text-ink">Hiệu Chỉnh Vị Trí Mô Hình</strong>
        </div>
        <span className={`text-xs px-2 py-0.5 rounded font-mono font-bold ${dirty ? 'bg-paper text-warn' : 'bg-paper text-accent'}`}>
          {dirty ? 'CHƯA LƯU' : 'ĐÃ LƯU'}
        </span>
      </div>

      <p className="text-xs text-muted mb-3">
        Kéo mũi tên trên mô hình hoặc dùng nút bên dưới để khớp với ảnh vệ tinh. Ghim đỏ là toạ độ chuẩn của địa điểm.
      </p>

      <div className="grid grid-cols-3 gap-1.5 p-1 mb-4 bg-sheet rounded-xl border border-line">
        {MODES.map(({ key, label, Icon }) => (
          <button key={key} id={`gizmo-mode-${key}`} type="button" onClick={() => props.onModeChange(key)}
            className={`flex items-center justify-center gap-1.5 py-1.5 rounded-lg font-medium transition-all ${mode === key ? 'bg-mark text-mark-ink font-bold shadow' : 'text-muted hover:text-accent'}`}>
            <Icon size={13} /> {label}
          </button>
        ))}
      </div>

      <div className="mb-4">
        <div className="flex justify-between items-center mb-1.5">
          <span className="text-muted">Dịch chuyển nhanh</span>
          <select id="nudge-step" value={nudgeStep} onChange={(e) => props.onNudgeStepChange(Number(e.target.value))}
            className="bg-sheet border border-line rounded px-1.5 py-0.5 text-ink">
            {[0.5, 1, 2, 5, 10].map((m) => <option key={m} value={m}>{m} m / lần</option>)}
          </select>
        </div>
        <div className="grid grid-cols-3 gap-1 w-32 mx-auto">
          <span />
          <button id="nudge-north" type="button" className={btn} title="Lên Bắc" onClick={() => props.onNudge(0, nudgeStep)}><ArrowUp size={13} className="mx-auto" /></button>
          <span />
          <button id="nudge-west" type="button" className={btn} title="Sang Tây" onClick={() => props.onNudge(-nudgeStep, 0)}><ArrowLeft size={13} className="mx-auto" /></button>
          <button id="snap-reference" type="button" className={btn} title="Đưa về ghim toạ độ chuẩn" onClick={props.onSnapToReference}><Crosshair size={13} className="mx-auto text-bad" /></button>
          <button id="nudge-east" type="button" className={btn} title="Sang Đông" onClick={() => props.onNudge(nudgeStep, 0)}><ArrowRight size={13} className="mx-auto" /></button>
          <span />
          <button id="nudge-south" type="button" className={btn} title="Xuống Nam" onClick={() => props.onNudge(0, -nudgeStep)}><ArrowDown size={13} className="mx-auto" /></button>
          <span />
        </div>
      </div>

      <div className="space-y-2.5">
        <div className="grid grid-cols-2 gap-2">
          <label className="block">
            <span className="text-muted">Vĩ độ (lat)</span>
            <input id="calib-lat" type="number" step="0.000005" value={c.latitude}
              onChange={(e) => props.onChange({ latitude: toNumber(e.target.value, c.latitude) })}
              className="w-full mt-1 bg-sheet border border-line rounded-lg px-2 py-1 font-mono text-ink focus:outline-none focus:border-mark" />
          </label>
          <label className="block">
            <span className="text-muted">Kinh độ (lng)</span>
            <input id="calib-lng" type="number" step="0.000005" value={c.longitude}
              onChange={(e) => props.onChange({ longitude: toNumber(e.target.value, c.longitude) })}
              className="w-full mt-1 bg-sheet border border-line rounded-lg px-2 py-1 font-mono text-ink focus:outline-none focus:border-mark" />
          </label>
        </div>

        <RangeRow id="calib-heading" label="Hướng mặt tiền (độ, từ Bắc theo chiều kim đồng hồ)" value={c.heading} min={0} max={359.5} step={0.5}
          unit="°" accent="accent-plate" onChange={(v) => props.onChange({ heading: v })}
          extra={<>
            <button type="button" className={btn} onClick={() => props.onChange({ heading: (c.heading + 359) % 360 })}>-1°</button>
            <button type="button" className={btn} onClick={() => props.onChange({ heading: (c.heading + 1) % 360 })}>+1°</button>
          </>} />
        <RangeRow id="calib-scale" label="Chiều cao thực tế (mét)" value={c.scale} min={5} max={150} step={0.5}
          unit="m" accent="accent-purple-400" onChange={(v) => props.onChange({ scale: Math.max(1, v) })} />
        <RangeRow id="calib-alt" label="Cao độ so với mặt đất (mét)" value={c.altitude} min={-10} max={30} step={0.1}
          unit="m" accent="accent-plate" onChange={(v) => props.onChange({ altitude: v })} />
      </div>

      <div className="pt-4 mt-3 border-t border-line flex gap-2">
        <button id="calib-save" type="button" onClick={props.onSave} disabled={saving || !dirty}
          className="flex-1 flex items-center justify-center gap-2 py-2 px-3 bg-plate hover:bg-plate-deep text-plate-ink font-bold rounded-xl transition-all shadow-lg disabled:opacity-50">
          {saving ? <span className="w-3.5 h-3.5 border-2 border-line border-t-white rounded-full animate-spin" /> : <Save size={14} />}
          {saving ? 'Đang lưu...' : 'Lưu Tọa Độ Vị Trí'}
        </button>
        <button id="calib-revert" type="button" onClick={props.onRevert} disabled={!dirty}
          className="py-2 px-3 bg-paper hover:bg-paper text-ink rounded-xl transition-all disabled:opacity-40"
          title="Hoàn tác về lần lưu gần nhất">
          <RotateCcw size={14} />
        </button>
      </div>

      {status && (
        <div className={`mt-2.5 p-2 border rounded-lg text-xs ${STATUS_STYLE[status.kind]}`}>{status.text}</div>
      )}
    </div>
  )
}

function RangeRow(props: {
  id: string; label: string; value: number; min: number; max: number; step: number
  unit: string; accent: string; onChange: (v: number) => void; extra?: ReactNode
}) {
  return (
    <div>
      <div className="flex justify-between items-center mb-1">
        <span className="text-muted">{props.label}</span>
        <span className="font-mono font-bold text-ink">{props.value.toFixed(1)}{props.unit}</span>
      </div>
      <div className="flex gap-1.5 items-center">
        <input id={`${props.id}-range`} type="range" min={props.min} max={props.max} step={props.step} value={props.value}
          onChange={(e) => props.onChange(toNumber(e.target.value, props.value))} className={`flex-1 ${props.accent}`} />
        <input id={props.id} type="number" step={props.step} value={props.value}
          onChange={(e) => props.onChange(toNumber(e.target.value, props.value))}
          className="w-16 bg-sheet border border-line rounded px-1.5 py-0.5 font-mono text-center text-ink" />
        {props.extra}
      </div>
    </div>
  )
}
