import type { ReactNode } from 'react'
import { CalendarClock, MapPinned, ReceiptText } from 'lucide-react'
import { BrandLogo } from './Brand'
import { RiverView } from './LivingPhoto'

const LINES = [
  { hue: 'orange', icon: CalendarClock, title: 'Mở ca và nhận khách', text: 'Cập nhật số chỗ, trả lời yêu cầu đặt chỗ.' },
  { hue: 'pink', icon: MapPinned, title: 'Có mặt trên bản đồ', text: 'Địa điểm đã duyệt xuất hiện trong lịch trình của du khách.' },
  { hue: 'gold', icon: ReceiptText, title: 'Báo giá tour', text: 'Tính giá vốn, biên lợi nhuận và gửi khách một đường link.' },
]

export function AuthLayout({ title, subtitle, children, wide }: { title: string; subtitle?: ReactNode; children: ReactNode; wide?: boolean }) {
  return (
    <div className="portal-auth">
      <section className="auth-view">
        <RiverView />
        <div className="auth-lines">
          <h2>Đón khách của Sài Gòn</h2>
          <ul className="grid max-w-md gap-2">
            {LINES.map((item) => (
              <li key={item.hue} data-hue={item.hue}><item.icon aria-hidden="true" /><span><b>{item.title}</b>{item.text}</span></li>
            ))}
          </ul>
        </div>
      </section>
      <section className="auth-form">
        <div className={wide ? 'w-full max-w-xl' : 'w-full max-w-sm'}>
          <div className="mb-10"><BrandLogo subtitle="Portal đối tác, điều hành và quản trị" /></div>
          <h1>{title}</h1>
          {subtitle && <p className="mt-2 text-muted">{subtitle}</p>}
          <div className="mt-7">{children}</div>
        </div>
      </section>
    </div>
  )
}
