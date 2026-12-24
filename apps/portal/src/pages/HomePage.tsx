import { useEffect, useState, type FormEvent } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { ArrowRight, Building2, Check, Lock, FileText, ShieldCheck, Store, type LucideIcon } from 'lucide-react'
import { useAuth } from '../auth/AuthContext'
import { RiverView } from '../components/LivingPhoto'
import { ApplicationForm, cleanApplication, EMPTY_APPLICATION } from '../components/ApplicationForm'
import { BrandLogo } from '../components/Brand'
import { UserMenu } from '../components/UserMenu'
import { Alert, Button, Modal, useToast } from '../components/ui'
import { authApi, errorMessage } from '../lib/api'
import type { Role } from '../lib/types'

type PortalWidget = {
  role: Role
  path: string
  title: string
  description: string
  icon: LucideIcon
  hue: string
  features: string[]
}

const WIDGETS: PortalWidget[] = [
  {
    role: 'provider', path: '/partner', title: 'Portal Đối tác', icon: Store,
    description: 'Quản lý hồ sơ cơ sở, trải nghiệm, slot và các yêu cầu đặt chỗ của khách.',
    hue: 'orange',
    features: ['Trải nghiệm, slot và lịch theo tuần', 'Đặt chỗ, đánh giá và doanh thu', 'Địa điểm và hồ sơ đối tác'],
  },
  {
    role: 'operator', path: '/operator', title: 'Portal Điều hành tour', icon: FileText,
    description: 'Lập báo giá tour, quản lý bảng giá nhà cung cấp và theo dõi biên lợi nhuận.',
    hue: 'teal',
    features: ['Báo giá và điểm hòa vốn', 'Bảng giá nhà cung cấp có phiên bản', 'Biên lợi nhuận và ROI'],
  },
  {
    role: 'admin', path: '/admin', title: 'Portal Quản trị', icon: ShieldCheck,
    description: 'Duyệt hồ sơ đối tác, quản lý người dùng và phân quyền trên toàn hệ thống.',
    hue: 'plum',
    features: ['Thống kê truy cập và hoạt động', 'Đối tác, người dùng và phân quyền', 'Địa điểm và nội dung website'],
  },
]

export function HomePage() {
  const { user, setUser } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const toast = useToast()
  const [denied, setDenied] = useState<Role | null>((location.state as { denied?: Role } | null)?.denied ?? null)
  const [applyOpen, setApplyOpen] = useState(false)
  const [application, setApplication] = useState(EMPTY_APPLICATION)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => { if (location.state) navigate('.', { replace: true, state: null }) }, [location.state, navigate])

  if (!user) return null
  const greetingName = user.display_name || user.email

  const open = (widget: PortalWidget) => {
    if (user.role === widget.role) navigate(widget.path)
    else setDenied(widget.role)
  }

  const apply = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      setUser(await authApi.applyAsPartner(cleanApplication(application)))
      setApplyOpen(false)
      toast.success('Đã gửi hồ sơ đối tác. Chúng tôi sẽ phản hồi qua email.')
      navigate('/partner')
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="gate">
      <header className="relative z-30 bg-white">
        <div className="mx-auto flex h-[72px] max-w-[1360px] items-center justify-between px-4 sm:px-8">
          <BrandLogo />
          <UserMenu />
        </div>
      </header>

      <main>
        <section className="gate-top">
          <RiverView />
          <p>Xin chào, {greetingName}</p>
          <h1>Bạn muốn vào portal nào?</h1>
        </section>

        <div className="gate-doors">
          {[...WIDGETS].sort((a, b) => Number(b.role === user.role) - Number(a.role === user.role)).map((widget) => {
            const allowed = user.role === widget.role
            return (
              <button key={widget.role} type="button" className="gate-door" data-hue={widget.hue} data-locked={allowed ? undefined : ''} onClick={() => open(widget)}>
                <widget.icon size={36} strokeWidth={1.75} aria-hidden="true" />
                <h2>{widget.title}</h2>
                <p>{widget.description}</p>
                <ul>
                  {widget.features.map((feature) => <li key={feature}><Check aria-hidden="true" />{feature}</li>)}
                </ul>
                <span>{allowed ? <>Vào portal <ArrowRight size={18} /></> : <><Lock size={17} /> Tài khoản này chưa có quyền</>}</span>
              </button>
            )
          })}
        </div>

        {!user.email_verified_at && (
          <div className="mx-auto max-w-[1360px] px-4 pb-10 sm:px-14">
            <Alert tone="amber" title="Email chưa được xác minh"
              action={<Button size="sm" variant="secondary" onClick={() => authApi.resendVerification().then(() => toast.success('Đã gửi lại email xác minh.')).catch((err) => toast.error(errorMessage(err)))}>Gửi lại email</Button>}>
              Kiểm tra hộp thư {user.email} để xác minh tài khoản.
            </Alert>
          </div>
        )}
      </main>

      <Modal open={denied !== null} onClose={() => setDenied(null)} size="sm"
        title={denied === 'provider' && user.role === 'traveler' ? 'Bạn chưa là đối tác' : 'Không có quyền truy cập'}
        footer={denied === 'provider' && user.role === 'traveler'
          ? <><Button variant="secondary" onClick={() => setDenied(null)}>Để sau</Button><Button icon={Building2} onClick={() => { setDenied(null); setApplyOpen(true) }}>Đăng ký làm đối tác</Button></>
          : <Button variant="secondary" onClick={() => setDenied(null)}>Đã hiểu</Button>}>
        <div className="flex gap-4">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-amber-50 text-amber-700"><Lock className="h-5 w-5" /></span>
          <p className="text-sm text-slate-600">
            {denied === 'provider'
              ? user.role === 'traveler'
                ? 'Tài khoản của bạn chưa được liên kết với hồ sơ đối tác. Gửi hồ sơ đăng ký để bắt đầu đưa trải nghiệm của bạn lên UrbanNexaAI.'
                : 'Portal Đối tác chỉ dành cho tài khoản đối tác. Tài khoản quản trị dùng Portal Quản trị.'
              : 'Portal Quản trị chỉ dành cho quản trị viên. Liên hệ quản trị viên hệ thống nếu bạn cần quyền này.'}
          </p>
        </div>
      </Modal>

      <Modal open={applyOpen} onClose={() => setApplyOpen(false)} size="lg" title="Đăng ký làm đối tác" description="Hồ sơ sẽ được đội ngũ UrbanNexaAI duyệt trong 1-2 ngày làm việc."
        footer={<><Button variant="secondary" onClick={() => setApplyOpen(false)}>Hủy</Button><Button type="submit" form="apply-form" loading={busy}>Gửi hồ sơ</Button></>}>
        <form id="apply-form" onSubmit={apply} className="space-y-5">
          {error && <Alert tone="red">{error}</Alert>}
          <ApplicationForm value={application} onChange={setApplication} />
        </form>
      </Modal>
    </div>
  )
}
