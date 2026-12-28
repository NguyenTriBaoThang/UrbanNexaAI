import { lazy, Suspense, useEffect } from 'react'
import { webOrigin } from './lib/webOrigin'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './auth/AuthContext'
import { GuestOnly, RequireAuth, RequirePermission, RequireRole } from './auth/guards'
import { ToastProvider } from './components/ui'
import { adminApi, partnerApi } from './lib/api'

// Stable references so the audit page does not refetch on every render.
const loadPartnerAudit = () => partnerApi.audit()
const loadAdminAudit = () => adminApi.audit(300)

function MapPreviewRedirect() {
  const target = `${webOrigin}/map-3d${location.search}${location.hash}`
  useEffect(() => {
    if (webOrigin !== location.origin) window.location.replace(target)
  }, [target])
  return <p>Đang mở bản đồ 3D… <a href={target}>Mở bản đồ</a></p>
}

const AdminMeshyPage = lazy(() => import('./pages/admin/AdminMeshyPage').then(m => ({ default: m.AdminMeshyPage })))
const AdminModuleHubPage = lazy(() => import('./pages/admin/AdminModuleHubPage').then(m => ({ default: m.AdminModuleHubPage })))
const AdminLandmarkStoriesPage = lazy(() => import('./pages/admin/AdminLandmarkStoriesPage').then(m => ({ default: m.AdminLandmarkStoriesPage })))
const AdminLayout = lazy(() => import('./pages/admin/AdminLayout').then(m => ({ default: m.AdminLayout })))
const AdminOverviewPage = lazy(() => import('./pages/admin/AdminOverviewPage').then(m => ({ default: m.AdminOverviewPage })))
const AdminPartnersPage = lazy(() => import('./pages/admin/AdminPartnersPage').then(m => ({ default: m.AdminPartnersPage })))
const AdminUsersPage = lazy(() => import('./pages/admin/AdminUsersPage').then(m => ({ default: m.AdminUsersPage })))
const AdminContentPage = lazy(() => import('./pages/admin/AdminContentPage').then(m => ({ default: m.AdminContentPage })))
const AdminPlaceEditorPage = lazy(() => import('./pages/admin/AdminPlaceEditorPage').then(m => ({ default: m.AdminPlaceEditorPage })))
const AdminPlacesPage = lazy(() => import('./pages/admin/AdminPlacesPage').then(m => ({ default: m.AdminPlacesPage })))
const AdminReviewsPage = lazy(() => import('./pages/admin/AdminReviewsPage').then(m => ({ default: m.AdminReviewsPage })))
const AdminSiteSettingsPage = lazy(() => import('./pages/admin/AdminSiteSettingsPage').then(m => ({ default: m.AdminSiteSettingsPage })))
const AdminRbacPage = lazy(() => import('./pages/admin/AdminRbacPage').then(m => ({ default: m.AdminRbacPage })))
const AdminImportsPage = lazy(() => import('./pages/admin/AdminImportsPage').then(m => ({ default: m.AdminImportsPage })))
const AdminIntegrationsPage = lazy(() => import('./pages/admin/AdminIntegrationsPage').then(m => ({ default: m.AdminIntegrationsPage })))
const AdminOperationsPage = lazy(() => import('./pages/admin/AdminOperationsPage').then(m => ({ default: m.AdminOperationsPage })))
const AdminAiToolsPage = lazy(() => import('./pages/admin/AdminAiToolsPage').then(m => ({ default: m.AdminAiToolsPage })))
const AdminAssistantRunsPage = lazy(() => import('./pages/admin/AdminAssistantRunsPage').then(m => ({ default: m.AdminAssistantRunsPage })))
const AdminFloodRiskPage = lazy(() => import('./pages/admin/AdminFloodRiskPage').then(m => ({ default: m.AdminFloodRiskPage })))
const H3Workspace = lazy(() => import('./pages/admin/h3/H3Workspace'))
const AdminGeoCatalogPage = lazy(() => import('./pages/admin/AdminGeoCatalogPage').then(m => ({ default: m.AdminGeoCatalogPage })))
const AdminDigitalTwinPage = lazy(() => import('./pages/admin/AdminDigitalTwinPage').then(m => ({ default: m.AdminDigitalTwinPage })))
const AccountPage = lazy(() => import('./pages/AccountPage').then(m => ({ default: m.AccountPage })))
const AuditLogPage = lazy(() => import('./pages/AuditLogPage').then(m => ({ default: m.AuditLogPage })))
const OperatorLayout = lazy(() => import('./pages/operator/OperatorLayout').then(m => ({ default: m.OperatorLayout })))
const OperatorOverviewPage = lazy(() => import('./pages/operator/OperatorOverviewPage').then(m => ({ default: m.OperatorOverviewPage })))
const OperatorSettingsPage = lazy(() => import('./pages/operator/OperatorSettingsPage').then(m => ({ default: m.OperatorSettingsPage })))
const OperatorReconcilePage = lazy(() => import('./pages/operator/OperatorReconcilePage').then(m => ({ default: m.OperatorReconcilePage })))
const OperatorMarginPage = lazy(() => import('./pages/operator/OperatorMarginPage').then(m => ({ default: m.OperatorMarginPage })))
const OperatorRoiPage = lazy(() => import('./pages/operator/OperatorRoiPage').then(m => ({ default: m.OperatorRoiPage })))
const OperatorRateCardsPage = lazy(() => import('./pages/operator/OperatorRateCardsPage').then(m => ({ default: m.OperatorRateCardsPage })))
const OperatorQuotesPage = lazy(() => import('./pages/operator/OperatorQuotesPage').then(m => ({ default: m.OperatorQuotesPage })))
const OperatorQuoteNewPage = lazy(() => import('./pages/operator/OperatorQuoteNewPage').then(m => ({ default: m.OperatorQuoteNewPage })))
const OperatorQuoteDetailPage = lazy(() => import('./pages/operator/OperatorQuoteDetailPage').then(m => ({ default: m.OperatorQuoteDetailPage })))
const PartnerAnalyticsPage = lazy(() => import('./pages/partner/PartnerAnalyticsPage').then(m => ({ default: m.PartnerAnalyticsPage })))
const PartnerCalendarPage = lazy(() => import('./pages/partner/PartnerCalendarPage').then(m => ({ default: m.PartnerCalendarPage })))
const PartnerPlacesPage = lazy(() => import('./pages/partner/PartnerPlacesPage').then(m => ({ default: m.PartnerPlacesPage })))
const PartnerReviewsPage = lazy(() => import('./pages/partner/PartnerReviewsPage').then(m => ({ default: m.PartnerReviewsPage })))
const PartnerSlotAssistantPage = lazy(() => import('./pages/partner/PartnerSlotAssistantPage').then(m => ({ default: m.PartnerSlotAssistantPage })))
const PartnerEvidencePage = lazy(() => import('./pages/partner/PartnerEvidencePage').then(m => ({ default: m.PartnerEvidencePage })))
const ForgotPasswordPage = lazy(() => import('./pages/auth/AccountPages').then(m => ({ default: m.ForgotPasswordPage })))
const ResetPasswordPage = lazy(() => import('./pages/auth/AccountPages').then(m => ({ default: m.ResetPasswordPage })))
const LoginPage = lazy(() => import('./pages/auth/LoginPage').then(m => ({ default: m.LoginPage })))
const RegisterPage = lazy(() => import('./pages/auth/RegisterPage').then(m => ({ default: m.RegisterPage })))
const HomePage = lazy(() => import('./pages/HomePage').then(m => ({ default: m.HomePage })))
const PartnerBookingsPage = lazy(() => import('./pages/partner/PartnerBookingsPage').then(m => ({ default: m.PartnerBookingsPage })))
const PartnerExperiencesPage = lazy(() => import('./pages/partner/PartnerExperiencesPage').then(m => ({ default: m.PartnerExperiencesPage })))
const PartnerLayout = lazy(() => import('./pages/partner/PartnerLayout').then(m => ({ default: m.PartnerLayout })))
const PartnerOverviewPage = lazy(() => import('./pages/partner/PartnerOverviewPage').then(m => ({ default: m.PartnerOverviewPage })))
const PartnerProfilePage = lazy(() => import('./pages/partner/PartnerProfilePage').then(m => ({ default: m.PartnerProfilePage })))

export function App() {
  return (
    <BrowserRouter>
      <ToastProvider>
        <AuthProvider>
          <Suspense fallback={<div role="status" className="portal-pending">UrbanNexaAI…</div>}>
          <Routes>
            <Route path="/map-3d" element={<MapPreviewRedirect />} />
            <Route element={<GuestOnly />}>
              <Route path="/login" element={<LoginPage />} />
              <Route path="/register" element={<RegisterPage />} />
              <Route path="/forgot-password" element={<ForgotPasswordPage />} />
            </Route>
            <Route path="/reset-password" element={<ResetPasswordPage />} />

            <Route element={<RequireAuth />}>
              <Route path="/" element={<HomePage />} />
              <Route element={<RequireRole role="provider" />}>
                <Route path="/partner" element={<PartnerLayout />}>
                  <Route index element={<PartnerOverviewPage />} />
                  <Route element={<RequirePermission permission="provider:experience" />}>
                    <Route path="experiences" element={<PartnerExperiencesPage />} />
                  </Route>
                  <Route element={<RequirePermission permission="provider:booking_read" />}>
                    <Route path="bookings" element={<PartnerBookingsPage />} />
                  </Route>
                  <Route element={<RequirePermission permission="provider:profile" />}>
                    <Route path="profile" element={<PartnerProfilePage />} />
                  </Route>
                  <Route element={<RequirePermission permission="provider:analytics" />}>
                    <Route path="analytics" element={<PartnerAnalyticsPage />} />
                  </Route>
                  <Route element={<RequirePermission permission="provider:experience" />}>
                    <Route path="calendar" element={<PartnerCalendarPage />} />
                  </Route>
                  <Route element={<RequirePermission permission="provider:poi" />}>
                    <Route path="places" element={<PartnerPlacesPage />} />
                  </Route>
                  <Route element={<RequirePermission permission="provider:reviews" />}>
                    <Route path="reviews" element={<PartnerReviewsPage />} />
                  </Route>
                  <Route element={<RequirePermission permission="provider:slot_assist" />}>
                    <Route path="slot-assistant" element={<PartnerSlotAssistantPage />} />
                  </Route>
                  <Route element={<RequirePermission permission="provider:evidence" />}>
                    <Route path="evidence" element={<PartnerEvidencePage />} />
                  </Route>
                  <Route element={<RequirePermission permission="provider:audit" />}>
                    <Route path="activity" element={<AuditLogPage title="Nhật ký hoạt động" description="Các thay đổi trên trải nghiệm, slot và địa điểm của bạn." load={loadPartnerAudit} />} />
                  </Route>
                  <Route path="module-hub" element={<AdminModuleHubPage />} />
                  <Route path="account" element={<AccountPage />} />
                </Route>
              </Route>
              <Route element={<RequireRole role="operator" />}>
                <Route path="/operator" element={<OperatorLayout />}>
                  <Route index element={<OperatorOverviewPage />} />
                  <Route element={<RequirePermission permission="operator:quote" />}>
                    <Route path="quotes" element={<OperatorQuotesPage />} />
                    <Route path="quotes/new" element={<OperatorQuoteNewPage />} />
                    <Route path="quotes/:id" element={<OperatorQuoteDetailPage />} />
                  </Route>
                  <Route element={<RequirePermission permission="operator:rate_card" />}>
                    <Route path="rate-cards" element={<OperatorRateCardsPage />} />
                  </Route>
                  <Route element={<RequirePermission permission="operator:reconcile" />}>
                    <Route path="reconcile" element={<OperatorReconcilePage />} />
                  </Route>
                  <Route element={<RequirePermission permission="operator:analytics" />}>
                    <Route path="margin" element={<OperatorMarginPage />} />
                    <Route path="roi" element={<OperatorRoiPage />} />
                  </Route>
                  <Route element={<RequirePermission permission="operator:settings" />}>
                    <Route path="settings" element={<OperatorSettingsPage />} />
                  </Route>
                  <Route path="module-hub" element={<AdminModuleHubPage />} />
                  <Route path="account" element={<AccountPage />} />
                </Route>
              </Route>
              <Route element={<RequireRole role="admin" />}>
                <Route path="/admin" element={<AdminLayout />}>
                  <Route element={<RequirePermission permission="admin:models_3d" />}>
                    <Route path="meshy" element={<AdminMeshyPage />} />
                    <Route path="digital-twin" element={<AdminDigitalTwinPage />} />
                  </Route>
                  <Route element={<RequirePermission permission="admin:dashboard" />}>
                    <Route index element={<AdminOverviewPage />} />
                  </Route>
                  <Route element={<RequirePermission permission="admin:providers" />}>
                    <Route path="partners" element={<AdminPartnersPage />} />
                  </Route>
                  <Route element={<RequirePermission permission="admin:users" />}>
                    <Route path="users" element={<AdminUsersPage />} />
                  </Route>
                  <Route element={<RequirePermission permission="admin:rbac" />}>
                    <Route path="rbac" element={<AdminRbacPage />} />
                  </Route>
                  <Route element={<RequirePermission permission="admin:places" />}>
                    <Route path="places" element={<AdminPlacesPage />} />
                    <Route path="geo-catalog" element={<AdminGeoCatalogPage />} />
                    <Route path="h3-pois" element={<H3Workspace />} />
                  </Route>
                  <Route element={<RequirePermission permission="admin:places" />}>
                    <Route path="places/:placeId" element={<AdminPlaceEditorPage />} />
                  </Route>
                  <Route element={<RequirePermission permission="admin:reviews" />}>
                    <Route path="reviews" element={<AdminReviewsPage />} />
                  </Route>
                  <Route element={<RequirePermission permission="admin:content" />}>
                    <Route path="content" element={<AdminContentPage />} />
                    <Route path="landmark-stories" element={<AdminLandmarkStoriesPage />} />
                  </Route>
                  <Route element={<RequirePermission anyOf={['admin:place_import', 'admin:duplicates']} />}>
                    <Route path="imports" element={<AdminImportsPage />} />
                  </Route>
                  <Route element={<RequirePermission permission="admin:integrations" />}>
                    <Route path="integrations" element={<AdminIntegrationsPage />} />
                  </Route>
                  <Route element={<RequirePermission permission="ops:read" />}>
                    <Route path="operations" element={<AdminOperationsPage />} />
                  </Route>
                  <Route element={<RequirePermission permission="admin:system" />}>
                    <Route path="site-settings" element={<AdminSiteSettingsPage />} />
                  </Route>
                  <Route element={<RequirePermission permission="admin:ai_tools" />}>
                    <Route path="ai-tools" element={<AdminAiToolsPage />} />
                    <Route path="assistant-runs" element={<AdminAssistantRunsPage />} />
                  </Route>
                  <Route path="flood-risk" element={<AdminFloodRiskPage />} />
                  <Route path="module-hub" element={<AdminModuleHubPage />} />
                  <Route element={<RequirePermission permission="admin:audit" />}>
                    <Route path="audit" element={<AuditLogPage title="Nhật ký hệ thống" description="Mọi thay đổi quan trọng do người dùng và quản trị viên thực hiện." load={loadAdminAudit} />} />
                  </Route>
                  <Route path="account" element={<AccountPage />} />
                </Route>
              </Route>
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
          </Suspense>
        </AuthProvider>
      </ToastProvider>
    </BrowserRouter>
  )
}
