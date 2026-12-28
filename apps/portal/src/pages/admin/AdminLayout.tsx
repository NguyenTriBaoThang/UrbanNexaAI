import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { Activity, Bot, Box, Building2, CloudRain, FileText, Hexagon, History, KeyRound, Layers, LayoutDashboard, MapPinned, MessageSquare, MessageSquareText, PlugZap, Settings2, UserCog, Users } from 'lucide-react'
import { FileInput } from 'lucide-react'
import { BrandLogo } from '../../components/Brand'
import { MfaCard } from '../../components/MfaCard'
import { PortalShell } from '../../components/PortalShell'
import { PageHeader, Spinner } from '../../components/ui'
import { UserMenu } from '../../components/UserMenu'
import { useAuth } from '../../auth/AuthContext'
import { adminApi, authApi } from '../../lib/api'
import type { NavGroup } from '../../components/PortalShell'

const PendingContext = createContext<{ pending: number; refreshPending: () => void }>({ pending: 0, refreshPending: () => undefined })
export const usePendingPartners = () => useContext(PendingContext)

export function AdminLayout() {
  const [pending, setPending] = useState(0)
  const { can } = useAuth()
  // When the server requires two-factor authentication for administrators, nothing else works until it is on.
  const [mfaGate, setMfaGate] = useState<boolean | null>(null)
  useEffect(() => { authApi.mfaStatus().then((s) => setMfaGate(s.required && !s.enabled)).catch(() => setMfaGate(false)) }, [])
  const refreshPending = useCallback(() => {
    if (!can('admin:dashboard')) return
    adminApi.dashboard().then((data) => setPending(data.pending_partner_applications)).catch(() => undefined)
  }, [can])
  useEffect(() => { if (mfaGate === false) refreshPending() }, [mfaGate, refreshPending])

  if (mfaGate === null) return <div className="min-h-screen"><Spinner /></div>
  if (mfaGate) {
    return (
      <div className="min-h-screen">
        <header className="relative z-30 bg-white">
          <div className="mx-auto flex h-[72px] max-w-3xl items-center justify-between px-4"><BrandLogo subtitle="Portal Quản trị" /><UserMenu /></div>
        </header>
        <main className="mx-auto max-w-3xl px-4 py-10">
          <PageHeader title="Bảo vệ tài khoản quản trị" description="Hệ thống yêu cầu quản trị viên bật xác thực hai lớp trước khi vào khu vực quản trị." />
          <MfaCard onEnabled={() => setMfaGate(false)} />
        </main>
      </div>
    )
  }

  return (
    <PendingContext.Provider value={{ pending, refreshPending }}>
      <PortalShell
        area="Portal Quản trị"
        nav={visibleNav(can, [
          { items: [{ to: '/admin', hue: 'cobalt', label: 'Tổng quan', icon: LayoutDashboard, end: true, perm: 'admin:dashboard' }] },
          { title: 'Quản lý', items: [
            { to: '/admin/partners', hue: 'orange', label: 'Đối tác', icon: Building2, badge: pending, perm: 'admin:providers' },
            { to: '/admin/users', hue: 'teal', label: 'Người dùng', icon: Users, perm: 'admin:users' },
            { to: '/admin/rbac', hue: 'plum', label: 'Phân quyền', icon: KeyRound, perm: 'admin:rbac' },
          ] },
          { title: 'Nội dung', items: [
            { to: '/admin/digital-twin', hue: 'cobalt', label: 'Bản sao Số 3D & Hiệu chỉnh', icon: Box, perm: 'admin:models_3d' },
            { to: '/admin/meshy', hue: 'plum', label: 'Tạo mô hình 3D', icon: Bot, perm: 'admin:models_3d' },
            { to: '/admin/places', hue: 'pink', label: 'Địa điểm & Danh thắng', icon: MapPinned, perm: 'admin:places' },
            { to: '/admin/h3-pois', hue: 'teal', label: 'Quản lý POI theo ô H3', icon: Layers, perm: 'admin:places' },
            { to: '/admin/geo-catalog', hue: 'green', label: 'Bản đồ H3 & Địa giới', icon: Hexagon, perm: 'admin:places' },
            { to: '/admin/landmark-stories', hue: 'orange', label: 'Câu chuyện địa danh 3D', icon: History, perm: 'admin:content' },
            { to: '/admin/reviews', hue: 'gold', label: 'Đánh giá', icon: MessageSquare, perm: 'admin:reviews' },
            { to: '/admin/content', hue: 'teal', label: 'Nội dung website', icon: FileText, perm: 'admin:content' },
            { to: '/admin/imports', hue: 'cobalt', label: 'Nhập liệu & Trùng lặp', icon: FileInput, perm: ['admin:place_import', 'admin:duplicates'] },
          ] },
          { title: 'Hệ thống', items: [
            { to: '/admin/operations', hue: 'green', label: 'Vận hành', icon: Activity, perm: 'ops:read' },
            { to: '/admin/integrations', hue: 'orange', label: 'Tích hợp & API keys', icon: PlugZap, perm: 'admin:integrations' },
            { to: '/admin/site-settings', hue: 'pink', label: 'Cài đặt website', icon: Settings2, perm: 'admin:system' },
            { to: '/admin/ai-tools', hue: 'plum', label: 'Công cụ AI', icon: Bot, perm: 'admin:ai_tools' },
            { to: '/admin/assistant-runs', hue: 'cobalt', label: 'Lượt trò chuyện AI', icon: MessageSquareText, perm: 'admin:ai_tools' },
            { to: '/admin/flood-risk', hue: 'teal', label: 'Rủi ro ngập', icon: CloudRain },
            { to: '/admin/module-hub', hue: 'gold', label: 'Trung tâm Tính năng GeoAI', icon: Layers },
            { to: '/admin/audit', hue: 'cobalt', label: 'Nhật ký hệ thống', icon: History, perm: 'admin:audit' },
            { to: '/admin/account', hue: 'pink', label: 'Tài khoản', icon: UserCog },
          ] },
        ])}
      />
    </PendingContext.Provider>
  )
}

type GatedItem = NavGroup['items'][number] & { perm?: string | string[] }
type GatedGroup = { title?: string; items: GatedItem[] }

/** Drops nav entries the signed-in role may not use, and groups left empty. */
function visibleNav(can: (permission: string) => boolean, groups: GatedGroup[]): NavGroup[] {
  return groups
    .map((group) => ({
      title: group.title,
      items: group.items
        .filter((item) => !item.perm || [item.perm].flat().some(can))
        .map(({ perm: _perm, ...item }) => item),
    }))
    .filter((group) => group.items.length > 0)
}
