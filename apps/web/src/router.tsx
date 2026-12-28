import { RouteProblem } from './pages/RouteProblem'
import { lazy } from 'react'
import { createBrowserRouter } from 'react-router-dom'
import { AppLayout } from './layouts/AppLayout'
import { HomePage } from './pages/HomePage'
import { CustomerRoute, GuestRoute, RoleHome, RoleRoute } from './auth'

const ExplorePage = lazy(() => import('./pages/ExplorePage').then(m => ({ default: m.ExplorePage })))
const PlannerPage = lazy(() => import('./pages/PlannerPage').then(m => ({ default: m.PlannerPage })))
const ItineraryPage = lazy(() => import('./pages/ItineraryPage').then(m => ({ default: m.ItineraryPage })))
const ProviderPage = lazy(() => import('./pages/ProviderPage').then(m => ({ default: m.ProviderPage })))
const PortalRedirect = lazy(() => import('./pages/PortalRedirect').then(m => ({ default: m.PortalRedirect })))
const AboutPage = lazy(() => import('./pages/AboutPage').then(m => ({ default: m.AboutPage })))
const AuthPage = lazy(() => import('./pages/AuthPage').then(m => ({ default: m.AuthPage })))
const ProfilePage = lazy(() => import('./pages/ProfilePage').then(m => ({ default: m.ProfilePage })))
const SharedItineraryPage = lazy(() => import('./pages/SharedItineraryPage').then(m => ({ default: m.SharedItineraryPage })))
const QuotePage = lazy(() => import('./pages/QuotePage').then(m => ({ default: m.QuotePage })))
const QuoteResultPage = lazy(() => import('./pages/QuotePage').then(m => ({ default: m.QuoteResultPage })))
const CollaborativeItineraryPage = lazy(() => import('./pages/CollaborativeItineraryPage').then(m => ({ default: m.CollaborativeItineraryPage })))
const ComparePage = lazy(() => import('./pages/ComparePage').then(m => ({ default: m.ComparePage })))
const TripHistoryPage = lazy(() => import('./pages/TripHistoryPage').then(m => ({ default: m.TripHistoryPage })))
const ChatPage = lazy(() => import('./pages/TripChatPage'))
const UnifiedMapPage = lazy(() => import('./pages/UnifiedMapPage').then(m => ({ default: m.UnifiedMapPage })))
const ForgotPasswordPage = lazy(() => import('./pages/RecoveryPages').then(m => ({ default: m.ForgotPasswordPage })))
const ResetPasswordPage = lazy(() => import('./pages/RecoveryPages').then(m => ({ default: m.ResetPasswordPage })))
const GuidePage = lazy(() => import('./pages/GuidesPage').then(m => ({ default: m.GuidePage })))
const GuidesPage = lazy(() => import('./pages/GuidesPage').then(m => ({ default: m.GuidesPage })))
const PlaceDetailPage = lazy(() => import('./pages/PlaceDetailPage').then(m => ({ default: m.PlaceDetailPage })))
const PlacesPage = lazy(() => import('./pages/PlacesPage').then(m => ({ default: m.PlacesPage })))
const ExperiencePage = lazy(() => import('./pages/ExperiencePage').then(m => ({ default: m.ExperiencePage })))
const ModulesHubPage = lazy(() => import('./pages/ModulesHubPage').then(m => ({ default: m.ModulesHubPage })))
const CuisinePage = lazy(() => import('./pages/CuisinePage').then(m => ({ default: m.CuisinePage })))
const AdminContributionsPage = lazy(() => import('./pages/AdminContributionsPage').then(m => ({ default: m.AdminContributionsPage })))

export const router = createBrowserRouter([{
  element: <AppLayout />,
  children: [{ errorElement: <RouteProblem crashed />, children: [
    { path: '/', element: <RoleHome><HomePage /></RoleHome> },
    // Unified Map Hub (consolidates 2D Explore, 3D Landmarks, Directions, and Vietnam 34 Provinces)
    { path: '/map', element: <UnifiedMapPage defaultTab="explore" /> },
    { path: '/map-3d', element: <UnifiedMapPage defaultTab="3d" /> },
    { path: '/vietnam-map', element: <UnifiedMapPage defaultTab="vietnam" /> },
    { path: '/directions', element: <UnifiedMapPage defaultTab="directions" /> },
    { path: '/routing', element: <UnifiedMapPage defaultTab="directions" /> },
    // Public pages: anyone may read them, staff included.
    { path: '/explore', element: <ExplorePage /> },
    { path: '/cuisine', element: <CuisinePage /> },
    { path: '/modules', element: <ModulesHubPage /> },
    { path: '/m1-m5', element: <ModulesHubPage /> },
    { path: '/provider', element: <ProviderPage /> },
    { path: '/about', element: <AboutPage /> },
    { path: '/guides', element: <GuidesPage /> },
    { path: '/guides/:slug', element: <GuidePage /> },
    { path: '/places', element: <PlacesPage /> },
    { path: '/places/:placeId', element: <PlaceDetailPage /> },
    { path: '/experiences/:experienceId', element: <ExperiencePage /> },
    // Traveler features
    { element: <CustomerRoute />, children: [
      { path: '/chat', element: <ChatPage /> },
      { path: '/planner', element: <PlannerPage /> },
      { path: '/itinerary/:id', element: <ItineraryPage /> },
    ] },
    { path: '/shared/:token', element: <SharedItineraryPage /> },
    { path: '/q/result', element: <QuoteResultPage /> },
    { path: '/q/:token', element: <QuotePage /> },
    { path: '/collaborate/:token', element: <CollaborativeItineraryPage /> },
    { path: '/forgot-password', element: <ForgotPasswordPage /> },
    { path: '/reset-password', element: <ResetPasswordPage /> },
    { element: <GuestRoute />, children: [
      { path: '/login', element: <AuthPage /> },
      { path: '/register', element: <AuthPage register /> },
    ] },
    { element: <RoleRoute roles={['traveler', 'provider', 'admin']} />, children: [
      { path: '/profile', element: <ProfilePage /> },
    ] },
    { element: <RoleRoute roles={['traveler']} />, children: [
      { path: '/compare', element: <ComparePage /> },
      { path: '/history', element: <TripHistoryPage /> },
    ] },
    { element: <RoleRoute roles={['provider']} />, children: [
      { path: '/provider-portal', element: <PortalRedirect area="partner" /> },
    ] },
    { element: <RoleRoute roles={['admin']} />, children: [
      { path: '/admin', element: <PortalRedirect area="admin" /> },
      { path: '/admin/contributions', element: <AdminContributionsPage /> },
    ] },
    { path: '*', element: <RouteProblem /> },
  ] }],
}], {
  future: {
    v7_relativeSplatPath: true,
  },
})
