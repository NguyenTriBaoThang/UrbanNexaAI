import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from 'react'
import { AlertCircle, CheckCircle2, ChevronLeft, ChevronRight, Info, Loader2, X, type LucideIcon } from 'lucide-react'
import { initials } from '../lib/format'

export function cx(...classes: Array<string | false | null | undefined>) {
  return classes.filter(Boolean).join(' ')
}

/* ---------- Buttons ---------- */

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger' | 'success'
  size?: 'sm' | 'md' | 'lg'
  loading?: boolean
  icon?: LucideIcon
}

const BUTTON_VARIANTS = {
  primary: 'btn-primary bg-brand-600 text-plate-ink hover:bg-plate-deep',
  secondary: 'bg-white text-ink border border-field hover:border-accent hover:text-accent',
  ghost: 'text-slate-700 hover:bg-slate-100 hover:text-ink',
  danger: 'bg-rose-600 text-white hover:bg-rose-700',
  success: 'bg-emerald-600 text-white hover:bg-emerald-700',
}
const BUTTON_SIZES = { sm: 'min-h-9 px-3 text-sm gap-1.5', md: 'min-h-11 px-4 text-sm gap-2', lg: 'min-h-12 px-5 text-base gap-2' }

export function Button({ variant = 'primary', size = 'md', loading, icon: Icon, className, children, disabled, ...props }: ButtonProps) {
  return (
    <button
      {...props}
      disabled={disabled || loading}
      className={cx(
        'btn inline-flex items-center justify-center rounded-lg font-semibold disabled:cursor-not-allowed disabled:opacity-60',
        BUTTON_VARIANTS[variant], BUTTON_SIZES[size], className,
      )}
    >
      {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : Icon ? <Icon className="h-4 w-4" /> : null}
      {children}
    </button>
  )
}

export function IconButton({ icon: Icon, label, className, ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { icon: LucideIcon; label: string }) {
  return (
    <button {...props} aria-label={label} title={label}
      className={cx('inline-flex h-11 w-11 items-center justify-center rounded-lg text-slate-600 transition hover:bg-slate-100 hover:text-ink', className)}>
      <Icon className="h-4 w-4" />
    </button>
  )
}

/* ---------- Form controls ---------- */

export function Field({ label, hint, error, required, children, className }: { label: string; hint?: string; error?: string; required?: boolean; children: ReactNode; className?: string }) {
  return (
    <label className={cx('block', className)}>
      <span className="mb-1.5 block text-sm font-semibold text-slate-800">
        {label}{required && <span className="ml-0.5 text-rose-600">*</span>}
      </span>
      {children}
      {error ? <span className="mt-1 block text-xs text-rose-600">{error}</span> : hint ? <span className="mt-1 block text-xs text-slate-500">{hint}</span> : null}
    </label>
  )
}

export function Input({ className, invalid, ...props }: InputHTMLAttributes<HTMLInputElement> & { invalid?: boolean }) {
  return <input {...props} className={cx('input', invalid && 'input-error', className)} />
}

export function Textarea({ className, ...props }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...props} className={cx('input min-h-[96px] resize-y', className)} />
}

export function Select({ className, children, ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...props} className={cx('input pr-8', className)}>{children}</select>
}

export function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (value: boolean) => void; label: string }) {
  return (
    <button type="button" role="switch" aria-checked={checked} onClick={() => onChange(!checked)} className="inline-flex min-h-11 items-center gap-2.5 text-left text-sm font-medium text-slate-800">
      <span className={cx('relative h-6 w-11 shrink-0 rounded-full transition', checked ? 'bg-brand-600' : 'bg-field')}>
        <span className={cx('absolute left-1 top-1 h-4 w-4 rounded-full bg-[#fdfefe] transition-transform duration-300 ease-[var(--nx-spring)]', checked && 'translate-x-5')} />
      </span>
      {label}
    </button>
  )
}

/* ---------- Surfaces ---------- */

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={cx('min-w-0 rounded-xl bg-white', className)}>{children}</div>
}

export function CardHeader({ title, description, actions }: { title: ReactNode; description?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3 px-5 pb-3 pt-4">
      <div>
        <h2 className="text-lg font-bold leading-snug text-slate-900">{title}</h2>
        {description && <p className="mt-0.5 text-sm text-slate-500">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  )
}

export function PageHeader({ title, description, actions }: { title: string; description?: string; actions?: ReactNode }) {
  return (
    <header className="page-sign">
      <div>
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {actions && <div>{actions}</div>}
    </header>
  )
}

export function StatCard({ label, value, icon: Icon, tone = 'brand', hint }: { label: string; value: ReactNode; icon: LucideIcon; tone?: Tone; hint?: ReactNode }) {
  return (
    <div className="stat" data-hue={TONE_HUE[tone]}>
      <div><span><Icon size={19} aria-hidden="true" /></span>{label}</div>
      <strong>{value}</strong>
      {hint && <small>{hint}</small>}
    </div>
  )
}

/* ---------- Badges & status ---------- */

type Tone = 'brand' | 'gray' | 'green' | 'amber' | 'red' | 'violet'
const TONE_HUE: Record<Tone, string> = { brand: 'cobalt', gray: 'gray', green: 'green', amber: 'gold', red: 'red', violet: 'plum' }

export function Badge({ tone = 'gray', dot, children }: { tone?: Tone; dot?: boolean; children: ReactNode }) {
  return (
    <span data-hue={TONE_HUE[tone]} className="tint inline-flex items-center gap-1.5 whitespace-nowrap rounded-md px-2 py-0.5 text-xs font-semibold">
      {dot && <span className="h-2 w-2 rounded-full bg-accent" />}
      {children}
    </span>
  )
}

const STATUS: Record<string, [string, Tone]> = {
  // partner profile
  pending: ['Chờ duyệt', 'amber'], verified: ['Đã duyệt', 'green'], rejected: ['Từ chối', 'red'], suspended: ['Tạm khóa', 'red'],
  community: ['Có người kể', 'violet'],
  mock: ['Demo', 'gray'], simulated: ['Demo', 'gray'], hidden: ['Đã ẩn', 'gray'], draft: ['Nháp', 'gray'], published: ['Đã đăng', 'green'],
  // slots
  open: ['Còn chỗ', 'green'], available: ['Còn chỗ', 'green'], full: ['Hết chỗ', 'amber'], cancelled: ['Đã hủy', 'gray'],
  tentative: ['Tạm tính', 'violet'], unavailable: ['Không khả dụng', 'gray'],
  // bookings
  pending_provider: ['Chờ xác nhận', 'amber'], awaiting_payment: ['Chờ thanh toán', 'brand'], confirmed: ['Đã xác nhận', 'green'],
  cancellation_requested: ['Yêu cầu hủy', 'amber'], expired: ['Hết hạn', 'gray'], completed: ['Hoàn tất', 'green'],
  // quotes
  sent: ['Đã gửi', 'brand'], viewed: ['Khách đã xem', 'violet'], accepted: ['Khách chấp nhận', 'green'], deposit_paid: ['Đã đặt cọc', 'green'],
  won: ['Đã chốt', 'green'], lost: ['Không chốt', 'red'],
  // background work
  queued: ['Đang chờ', 'amber'], ready: ['Sẵn sàng', 'green'], uncertain: ['Cần đối chiếu', 'amber'], timeout: ['Hết thời gian chờ', 'amber'], running: ['Đang chạy', 'brand'], retry: ['Đang thử lại', 'amber'], failed: ['Lỗi', 'red'], ok: ['Bình thường', 'green'],
  succeeded: ['Thành công', 'green'], success: ['Thành công', 'green'], unknown: ['Chưa rõ', 'gray'], unreachable: ['Mất kết nối', 'red'],
  // users
  archived: ['Đã lưu trữ', 'gray'], active: ['Hoạt động', 'green'], inactive: ['Đã khóa', 'red'],
}

export const statusLabel = (status: string) => STATUS[status]?.[0] ?? status

export function StatusBadge({ status, label }: { status: string; label?: string }) {
  const [known, tone] = STATUS[status] ?? [status, 'gray' as Tone]
  return <Badge tone={tone} dot>{label ?? known}</Badge>
}

export function Avatar({ name, size = 'md' }: { name: string; size?: 'sm' | 'md' | 'lg' }) {
  const hues = ['cobalt', 'green', 'orange', 'plum', 'pink', 'teal']
  const hue = hues[[...name].reduce((sum, ch) => sum + ch.charCodeAt(0), 0) % hues.length]
  const dimension = { sm: 'h-7 w-7 text-xs', md: 'h-9 w-9 text-xs', lg: 'h-12 w-12 text-sm' }[size]
  return <span data-hue={hue} className={cx('tint inline-flex shrink-0 items-center justify-center rounded-full font-bold', dimension)}>{initials(name)}</span>
}

/* ---------- Feedback ---------- */

export function Alert({ tone = 'brand', title, children, action }: { tone?: 'brand' | 'green' | 'amber' | 'red'; title?: ReactNode; children?: ReactNode; action?: ReactNode }) {
  const Icon = tone === 'green' ? CheckCircle2 : tone === 'brand' ? Info : AlertCircle
  return (
    <div data-hue={TONE_HUE[tone]} role={tone === 'red' ? 'alert' : undefined} className="flex gap-3 rounded-xl bg-[var(--nx-soft)] p-4 text-sm text-ink">
      <Icon className="mt-0.5 h-5 w-5 shrink-0 text-accent" />
      <div className="min-w-0 flex-1">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className={cx(!!title && 'mt-1')}>{children}</div>}
      </div>
      {action && <div className="shrink-0 self-center">{action}</div>}
    </div>
  )
}

export function Spinner({ label = 'Đang tải…' }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 py-16 text-sm text-slate-500">
      <Loader2 className="h-5 w-5 animate-spin text-brand-600" /> {label}
    </div>
  )
}

export function EmptyState({ icon: Icon, title, description, action }: { icon: LucideIcon; title: string; description?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-14 text-center">
      <span className="flex h-12 w-12 items-center justify-center rounded-xl tint"><Icon className="h-6 w-6" /></span>
      <p className="mt-4 text-base font-bold text-slate-900">{title}</p>
      {description && <p className="mt-1 max-w-sm text-sm text-slate-500">{description}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  )
}

/* ---------- Overlays ---------- */

/** Escape closes; focus moves into the panel and goes back to where it was. */
function useOverlay(open: boolean, onClose: () => void) {
  const panel = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const handler = (event: KeyboardEvent) => { if (event.key === 'Escape') onClose() }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [open, onClose])
  useEffect(() => {
    if (!open) return
    const before = document.activeElement as HTMLElement | null
    if (!panel.current?.contains(before)) panel.current?.focus()
    // Tab must not wander into the page behind the dialog.
    const keep = (event: FocusEvent) => { if (!(event.target as Element).closest?.('[role=dialog]')) panel.current?.focus() }
    document.addEventListener('focusin', keep)
    return () => { document.removeEventListener('focusin', keep); before?.focus?.() }
  }, [open])
  return panel
}

export function Modal({ open, onClose, title, description, children, footer, size = 'md' }: {
  open: boolean; onClose: () => void; title: string; description?: string; children: ReactNode; footer?: ReactNode; size?: 'sm' | 'md' | 'lg'
}) {
  const panel = useOverlay(open, onClose)
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center p-4 sm:items-center">
      <div className="animate-fade-in absolute inset-0 bg-[#111a24]/55" onClick={onClose} />
      <div ref={panel} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title} className={cx('animate-pop-in relative outline-none flex max-h-[90vh] w-full flex-col rounded-2xl bg-white shadow-pop', { sm: 'max-w-md', md: 'max-w-lg', lg: 'max-w-2xl' }[size])}>
        <div className="flex items-start justify-between gap-4 px-6 pt-5">
          <div>
            <h2 className="text-xl font-bold leading-snug text-slate-900">{title}</h2>
            {description && <p className="mt-1 text-sm text-slate-500">{description}</p>}
          </div>
          <IconButton icon={X} label="Đóng" onClick={onClose} className="-mr-2 -mt-1" />
        </div>
        <div className="overflow-y-auto px-6 py-5">{children}</div>
        {footer && <div className="flex justify-end gap-2 rounded-b-2xl px-6 pb-5 pt-1">{footer}</div>}
      </div>
    </div>
  )
}

export function Drawer({ open, onClose, title, subtitle, children, footer }: {
  open: boolean; onClose: () => void; title: ReactNode; subtitle?: ReactNode; children: ReactNode; footer?: ReactNode
}) {
  const panel = useOverlay(open, onClose)
  if (!open) return null
  return (
    <div className="fixed inset-0 z-40">
      <div className="animate-fade-in absolute inset-0 bg-[#111a24]/55" onClick={onClose} />
      <div ref={panel} tabIndex={-1} role="dialog" aria-modal="true" aria-label={typeof title === 'string' ? title : undefined} className="animate-slide-in absolute inset-y-0 right-0 flex outline-none w-full max-w-xl flex-col bg-white shadow-pop">
        <div className="flex items-start justify-between gap-4 border-b border-slate-200 px-6 py-4">
          <div className="min-w-0">
            <div className="truncate text-xl font-bold text-slate-900">{title}</div>
            {subtitle && <div className="mt-0.5 text-sm text-slate-500">{subtitle}</div>}
          </div>
          <IconButton icon={X} label="Đóng" onClick={onClose} />
        </div>
        <div className="flex-1 overflow-y-auto px-6 py-5">{children}</div>
        {footer && <div className="flex flex-wrap justify-end gap-2 border-t border-slate-200 px-6 py-4">{footer}</div>}
      </div>
    </div>
  )
}

/* ---------- Navigation helpers ---------- */

export function Tabs<T extends string>({ value, onChange, items }: { value: T; onChange: (value: T) => void; items: Array<{ value: T; label: string; count?: number }> }) {
  return (
    <div className="segments">
      {items.map((item) => (
        <button key={item.value} type="button" aria-pressed={value === item.value} onClick={() => onChange(item.value)}>
          {item.label}
          {item.count !== undefined && <b>{item.count}</b>}
        </button>
      ))}
    </div>
  )
}

export function Pagination({ offset, limit, total, onChange }: { offset: number; limit: number; total: number; onChange: (offset: number) => void }) {
  if (total <= limit) return null
  const from = offset + 1
  const to = Math.min(offset + limit, total)
  return (
    <div className="flex items-center justify-between border-t border-slate-100 px-5 py-3 text-sm text-slate-500">
      <span>{from}-{to} trong {total}</span>
      <div className="flex gap-1">
        <IconButton icon={ChevronLeft} label="Trang trước" disabled={offset === 0} onClick={() => onChange(Math.max(0, offset - limit))} className="disabled:opacity-40" />
        <IconButton icon={ChevronRight} label="Trang sau" disabled={to >= total} onClick={() => onChange(offset + limit)} className="disabled:opacity-40" />
      </div>
    </div>
  )
}

export function DescriptionList({ items }: { items: Array<[string, ReactNode]> }) {
  return (
    <dl className="divide-y divide-slate-100">
      {items.map(([term, detail]) => (
        <div key={term} className="grid grid-cols-3 gap-4 py-2.5 text-sm">
          <dt className="text-slate-500">{term}</dt>
          <dd className="col-span-2 break-words text-slate-900">{detail || <span className="text-slate-400">—</span>}</dd>
        </div>
      ))}
    </dl>
  )
}

/* ---------- Toasts ---------- */

type Toast = { id: number; tone: 'success' | 'error' | 'info'; message: string }
const ToastContext = createContext<(tone: Toast['tone'], message: string) => void>(() => undefined)

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([])
  const push = useCallback((tone: Toast['tone'], message: string) => {
    const id = Date.now() + Math.random()
    setToasts((items) => [...items, { id, tone, message }])
    window.setTimeout(() => setToasts((items) => items.filter((item) => item.id !== id)), 4000)
  }, [])
  return (
    <ToastContext.Provider value={push}>
      {children}
      <div role="status" className="pointer-events-none fixed bottom-4 right-4 z-[60] flex w-[calc(100%-2rem)] max-w-sm flex-col gap-2">
        {toasts.map((toast) => (
          <div key={toast.id} className="animate-pop-in pointer-events-auto flex items-start gap-3 rounded-xl bg-white p-4 text-sm font-medium shadow-pop">
            {toast.tone === 'success'
              ? <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-600" />
              : toast.tone === 'info'
                ? <Info className="h-5 w-5 shrink-0 text-brand-600" />
                : <AlertCircle className="h-5 w-5 shrink-0 text-rose-600" />}
            <p className="text-slate-700">{toast.message}</p>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast() {
  const push = useContext(ToastContext)
  return useMemo(() => ({
    success: (message: string) => push('success', message),
    error: (message: string) => push('error', message),
    info: (message: string) => push('info', message),
  }), [push])
}

export function SectionTitle({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <div className="mb-2 flex items-center justify-between">
      <h4 className="text-sm font-bold text-slate-800">{children}</h4>
      {action}
    </div>
  )
}

export type PortalMapLayer = '2d' | '3d' | 'h3'

export function MapShell({
  title,
  subtitle,
  activeLayer = '3d',
  onLayerChange,
  footer,
  children,
}: {
  title: string
  subtitle?: string
  activeLayer?: PortalMapLayer
  onLayerChange?: (layer: PortalMapLayer) => void
  footer?: ReactNode
  children: ReactNode
}) {
  return (
    <Card className="overflow-hidden">
      <CardHeader title={title} description={subtitle}
        actions={onLayerChange && <Tabs value={activeLayer} onChange={onLayerChange} items={[{ value: '2d', label: '2D' }, { value: '3d', label: '3D' }, { value: 'h3', label: 'H3' }]} />} />
      <div className="min-h-[260px]">{children}</div>
      {footer && <div className="border-t border-slate-200 px-5 py-3 text-xs text-slate-500">{footer}</div>}
    </Card>
  )
}
