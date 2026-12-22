import type { ReactNode } from 'react'
import { CalendarClock, MapPinned, ShieldCheck } from 'lucide-react'
import { BrandLogo } from './Brand'

const HIGHLIGHTS = [
  { icon: CalendarClock, title: 'Slot theo thời gian thực', text: 'Mở ca, cập nhật số chỗ và nhận yêu cầu đặt chỗ ngay khi khách lên lịch trình.' },
  { icon: MapPinned, title: 'Hiện diện trên bản đồ 3D & H3', text: 'Địa điểm và trải nghiệm của bạn xuất hiện trong lịch trình AI gợi ý cho du khách.' },
  { icon: ShieldCheck, title: 'Đối tác & QA được xác minh', text: 'Hồ sơ và dữ liệu POI được kiểm định chuẩn H3 trước khi hiển thị.' },
]

export function AuthLayout({ title, subtitle, children, wide }: { title: string; subtitle?: ReactNode; children: ReactNode; wide?: boolean }) {
  return (
    <div className="portal-auth grid min-h-screen bg-white lg:grid-cols-[minmax(0,1.08fr)_minmax(0,1fr)]">
      <section className="relative hidden overflow-hidden bg-[#06101E] text-white lg:flex lg:flex-col">
        <div className="pointer-events-none absolute -left-24 top-24 h-80 w-80 rounded-full bg-emerald-500/20 blur-3xl" />
        <div className="pointer-events-none absolute -right-20 bottom-40 h-72 w-72 rounded-full bg-cyan-500/20 blur-3xl" />
        <div className="relative px-12 pt-10">
          <BrandLogo subtitle="Portal đối tác, điều hành & quản trị" dark />
        </div>
        <div className="relative px-12 pt-8 xl:pt-12">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/30 bg-emerald-500/10 px-3 py-1 text-xs font-semibold text-emerald-300">
            Tourism + Intelligent GeoAI
          </span>
          <h2 className="mt-4 max-w-lg text-[32px] font-bold leading-tight tracking-tight text-white">
            Đưa trải nghiệm địa phương đến <span className="bg-gradient-to-r from-emerald-400 to-cyan-300 bg-clip-text text-transparent">đúng du khách</span>.
          </h2>
          <ul className="mt-6 grid max-w-lg gap-4">
            {HIGHLIGHTS.map((item) => (
              <li key={item.title} className="flex gap-3.5">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-emerald-400/25 bg-[#0F2747] text-emerald-400 shadow-sm"><item.icon className="h-5 w-5" /></span>
                <div>
                  <p className="text-sm font-semibold text-white">{item.title}</p>
                  <p className="mt-0.5 text-sm text-slate-300">{item.text}</p>
                </div>
              </li>
            ))}
          </ul>
        </div>
        <div className="relative mt-auto h-[42vh] min-h-[250px] w-full overflow-hidden">
          <img src="/banner.jpg" alt="UrbanNexaAI: Intelligent GeoAI Platform" className="absolute inset-0 h-full w-full object-cover object-center" />
          <div className="absolute inset-x-0 top-0 h-2/5 bg-gradient-to-b from-[#06101E] via-[#06101E]/75 to-transparent" />
          <p className="absolute bottom-4 left-12 rounded-full border border-white/15 bg-[#06101E]/80 px-3.5 py-1 text-xs text-slate-200 backdrop-blur">
            © {new Date().getFullYear()} UrbanNexaAI · Intelligent GeoAI Platform
          </p>
        </div>
      </section>
      <section className="flex items-center justify-center px-4 py-10 sm:px-8">
        <div className={wide ? 'w-full max-w-xl' : 'w-full max-w-sm'}>
          <div className="mb-8 lg:hidden"><BrandLogo /></div>
          <h1 className="text-2xl font-bold tracking-tight text-ink">{title}</h1>
          {subtitle && <p className="mt-1.5 text-sm text-slate-500">{subtitle}</p>}
          <div className="mt-8">{children}</div>
        </div>
      </section>
    </div>
  )
}
