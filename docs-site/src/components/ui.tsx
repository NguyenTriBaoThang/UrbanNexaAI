import type { ReactNode } from 'react'
import { usePrefs } from '../atlas/Prefs'
import { STATUS_LABEL, type Status } from '../data/site'

const statusVi: Record<Status, string> = {
  verified: 'Đã kiểm thử',
  implemented: 'Đã triển khai',
  partial: 'Triển khai một phần',
  experimental: 'Thử nghiệm',
  planned: 'Dự kiến',
}
const headings: Record<string, string> = {
  Architecture: 'Kiến trúc',
  'AI Concierge': 'Trợ lý AI',
  Planning: 'Lập lịch trình',
  'Machine Learning': 'Học máy',
  Platform: 'Nền tảng',
  Demo: 'Hướng dẫn',
  Roadmap: 'Lộ trình',
}

export function StatusBadge({ status }: { status: Status }) {
  const { vi } = usePrefs()
  return <span className={`badge badge-${status}`}>{vi ? statusVi[status] : STATUS_LABEL[status]}</span>
}

const introductions: Record<string, [string, string]> = {
  Architecture: [
    'Hệ thống kết nối ra sao?',
    'Chọn một thành phần để xem dữ liệu đầu vào, kết quả đầu ra và vị trí trong mã nguồn. Các đường nối thể hiện cách ứng dụng du khách và cổng vận hành dùng chung dịch vụ.',
  ],
  'AI Concierge': [
    'Từ lời nhắn đến ràng buộc',
    'Trợ lý tách ngày đi, số người, sở thích và ngân sách từ lời nhắn. Thử một yêu cầu mẫu để xem dữ liệu có cấu trúc mà bộ lập lịch cần nhận.',
  ],
  Planning: [
    'Kiểm tra một lịch trình',
    'Theo dõi cách bộ lập lịch lọc ứng viên, ghép chặng và kiểm tra giờ mở cửa, sức chứa, chi phí cùng hạn trở về. Thử thay đổi điều kiện để xem lịch mới khác gì lịch cũ.',
  ],
  'Machine Learning': [
    'Tìm kiếm, xếp hạng và báo giá',
    'Các mô hình hỗ trợ truy xuất theo ý nghĩa, xếp hạng gợi ý, dự báo khả năng chốt báo giá và phân tích rủi ro. Tính khả thi của lịch vẫn do các quy tắc nghiệp vụ kiểm tra.',
  ],
  Platform: [
    'Bốn vai trò trên cùng một danh mục',
    'Du khách lập lịch và yêu cầu đặt chỗ. Đối tác vận hành trải nghiệm, điều hành tour tính giá, quản trị viên kiểm soát quyền và chất lượng dữ liệu. Máy chủ kiểm tra quyền cho từng yêu cầu.',
  ],
  API: [
    'Tra cứu API',
    'Lọc theo phương thức HTTP, đường dẫn hoặc nhóm chức năng. Mở từng dòng có ví dụ để xem dữ liệu gửi đi và phản hồi rút gọn. Trang này chỉ đọc tài liệu lưu sẵn.',
  ],
  Demo: [
    'Trình diễn trong bảy phút',
    'Bắt đầu từ ứng dụng du khách ở cổng 8080, mở trình mô phỏng tại đây để so sánh tuyến và chuyển sang cổng vận hành ở 8081 khi giới thiệu vai trò đối tác.',
  ],
  Roadmap: [
    'Tiến trình phát triển',
    'Đối chiếu các mốc triển khai đã ghi nhận với mục tiêu nghiên cứu trong phần 2.6 của cẩm nang. Trạng thái từng mục phản ánh thời điểm viết tài liệu.',
  ],
}

export function PageHeader({ eyebrow, title, lead }: { eyebrow: string; title: string; lead: ReactNode }) {
  const { vi } = usePrefs()
  const intro = vi && introductions[eyebrow]
  return (
    <header className="page-head" lang={intro ? 'vi' : 'en'}>
      <p className="eyebrow mono">{vi ? (headings[eyebrow] ?? eyebrow) : eyebrow}</p>
      <h1>{intro ? intro[0] : title}</h1>
      <p className="lead">{intro ? intro[1] : lead}</p>
    </header>
  )
}

export function DemoLabel({ children }: { children?: ReactNode }) {
  const { vi } = usePrefs()
  return (
    <p className="demo-label">
      <span className="dot" aria-hidden /> {vi ? 'Mô phỏng với dữ liệu mẫu' : 'Interactive demo with sample data'}
      {children ? ` · ${children}` : ''}
    </p>
  )
}

export function Callout({
  tone = 'note',
  title,
  children,
}: {
  tone?: 'note' | 'warn'
  title: string
  children: ReactNode
}) {
  return (
    <aside className={`callout callout-${tone}`}>
      <strong>{title}</strong>
      <div>{children}</div>
    </aside>
  )
}

export function Src({ path }: { path: string }) {
  return <code className="src mono">{path}</code>
}
