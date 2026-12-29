# Kiểm kê màn hình

Mã nguồn có 31 mục đường dẫn ở Web và 53 mục ở Portal, tính cả bí danh, trang chuyển tiếp và đường dẫn dự phòng. Bảng liệt kê đường dẫn cùng component cấp route. Các điều kiện chi tiết nằm trong router và cơ chế phân quyền ở API.

## Web du khách

Nguồn [router.tsx](apps/web/src/router.tsx). Khung chung AppLayout, thanh điều hướng, kiểu chữ, chế độ sáng và tối áp dụng toàn Web. Trang chủ có cấu trúc mới. Địa điểm, cẩm nang, biểu mẫu, đăng nhập, trợ lý và lập lịch dùng thêm các quy tắc riêng. Các trang phụ giữ cấu trúc nghiệp vụ.

| URL | Component | Phạm vi |
|---|---|---|
| `/` | RoleHome | Công khai hoặc điều hướng theo phiên |
| `/map-3d` | Map3DPage | Công khai hoặc điều hướng theo phiên |
| `/explore` | ExplorePage | Công khai hoặc điều hướng theo phiên |
| `/modules` | ModulesHubPage | Công khai hoặc điều hướng theo phiên |
| `/m1-m5` | ModulesHubPage | Công khai hoặc điều hướng theo phiên |
| `/provider` | ProviderPage | Công khai hoặc điều hướng theo phiên |
| `/about` | AboutPage | Công khai hoặc điều hướng theo phiên |
| `/guides` | GuidesPage | Công khai hoặc điều hướng theo phiên |
| `/guides/:slug` | GuidePage | Công khai hoặc điều hướng theo phiên |
| `/places` | PlacesPage | Công khai hoặc điều hướng theo phiên |
| `/places/:placeId` | PlaceDetailPage | Công khai hoặc điều hướng theo phiên |
| `/experiences/:experienceId` | ExperiencePage | Công khai hoặc điều hướng theo phiên |
| `/chat` | TripChatPage. ChatPage khi mở từ "Sửa bằng chat" của lịch đã lưu | CustomerRoute, khách chat được, lưu cần Traveler |
| `/planner` | PlannerPage | CustomerRoute, một số thao tác cần Traveler |
| `/directions` | DirectionsPage | CustomerRoute, một số thao tác cần Traveler |
| `/routing` | DirectionsPage | CustomerRoute, một số thao tác cần Traveler |
| `/itinerary/:id` | ItineraryPage | CustomerRoute, một số thao tác cần Traveler |
| `/shared/:token` | SharedItineraryPage | Liên kết có token |
| `/q/result` | QuoteResultPage | Công khai hoặc điều hướng theo phiên |
| `/q/:token` | QuotePage | Liên kết có token |
| `/collaborate/:token` | CollaborativeItineraryPage | Liên kết có token |
| `/forgot-password` | ForgotPasswordPage | Công khai hoặc điều hướng theo phiên |
| `/reset-password` | ResetPasswordPage | Công khai hoặc điều hướng theo phiên |
| `/login` | AuthPage | Khách chưa đăng nhập |
| `/register` | AuthPage | Khách chưa đăng nhập |
| `/profile` | ProfilePage | Traveler, provider, admin |
| `/compare` | ComparePage | Traveler |
| `/history` | TripHistoryPage | Traveler |
| `/provider-portal` | PortalRedirect | Provider → Portal |
| `/admin` | PortalRedirect | Admin → Portal |

## Portal

Nguồn [App.tsx](apps/portal/src/App.tsx). Các trang trong PortalShell dùng thanh bên, tiêu đề, thẻ số liệu, bảng, điều khiển và focus chung. Giao diện nghiệp vụ con và việc ẩn hiện theo quyền tiếp tục do từng module quản lý.

| URL | Component | Phạm vi |
|---|---|---|
| `/map-3d` | MapPreviewRedirect | Theo phiên hoặc chuyển hướng |
| `/login` | LoginPage | Theo phiên hoặc chuyển hướng |
| `/register` | RegisterPage | Theo phiên hoặc chuyển hướng |
| `/forgot-password` | ForgotPasswordPage | Theo phiên hoặc chuyển hướng |
| `/reset-password` | ResetPasswordPage | Theo phiên hoặc chuyển hướng |
| `/` | HomePage | Theo phiên hoặc chuyển hướng |
| `/partner` | PartnerOverviewPage | Provider và quyền tương ứng |
| `/partner/experiences` | PartnerExperiencesPage | Provider và quyền tương ứng |
| `/partner/bookings` | PartnerBookingsPage | Provider và quyền tương ứng |
| `/partner/profile` | PartnerProfilePage | Provider và quyền tương ứng |
| `/partner/analytics` | PartnerAnalyticsPage | Provider và quyền tương ứng |
| `/partner/calendar` | PartnerCalendarPage | Provider và quyền tương ứng |
| `/partner/places` | PartnerPlacesPage | Provider và quyền tương ứng |
| `/partner/reviews` | PartnerReviewsPage | Provider và quyền tương ứng |
| `/partner/slot-assistant` | PartnerSlotAssistantPage | Provider và quyền tương ứng |
| `/partner/evidence` | PartnerEvidencePage | Provider và quyền tương ứng |
| `/partner/activity` | AuditLogPage | Provider và quyền tương ứng |
| `/partner/module-hub` | AdminModuleHubPage | Provider và quyền tương ứng |
| `/partner/account` | AccountPage | Provider và quyền tương ứng |
| `/operator` | OperatorOverviewPage | Operator và quyền tương ứng |
| `/operator/quotes` | OperatorQuotesPage | Operator và quyền tương ứng |
| `/operator/quotes/new` | OperatorQuoteNewPage | Operator và quyền tương ứng |
| `/operator/quotes/:id` | OperatorQuoteDetailPage | Operator và quyền tương ứng |
| `/operator/rate-cards` | OperatorRateCardsPage | Operator và quyền tương ứng |
| `/operator/reconcile` | OperatorReconcilePage | Operator và quyền tương ứng |
| `/operator/margin` | OperatorMarginPage | Operator và quyền tương ứng |
| `/operator/roi` | OperatorRoiPage | Operator và quyền tương ứng |
| `/operator/settings` | OperatorSettingsPage | Operator và quyền tương ứng |
| `/operator/module-hub` | AdminModuleHubPage | Operator và quyền tương ứng |
| `/operator/account` | AccountPage | Operator và quyền tương ứng |
| `/admin/meshy` | AdminMeshyPage | Admin và quyền tương ứng |
| `/admin/digital-twin` | AdminDigitalTwinPage | Admin và quyền tương ứng |
| `/admin` | AdminOverviewPage | Admin và quyền tương ứng |
| `/admin/partners` | AdminPartnersPage | Admin và quyền tương ứng |
| `/admin/users` | AdminUsersPage | Admin và quyền tương ứng |
| `/admin/rbac` | AdminRbacPage | Admin và quyền tương ứng |
| `/admin/places` | AdminPlacesPage | Admin và quyền tương ứng |
| `/admin/h3-pois` | H3Workspace, POI và đường theo ô H3 chuẩn | Admin có `admin:places` |
| `/admin/geo-catalog` | AdminGeoCatalogPage, mở bản nháp bằng `?poi=…&version=…` | Admin có `admin:places` |
| `/admin/places/:placeId` | AdminPlaceEditorPage | Admin và quyền tương ứng |
| `/admin/assistant-runs` | AdminAssistantRunsPage | Admin có `admin:ai_tools` |
| `/admin/reviews` | AdminReviewsPage | Admin và quyền tương ứng |
| `/admin/content` | AdminContentPage | Admin và quyền tương ứng |
| `/admin/landmark-stories` | AdminLandmarkStoriesPage | Admin và quyền tương ứng |
| `/admin/imports` | AdminImportsPage | Admin và quyền tương ứng |
| `/admin/integrations` | AdminIntegrationsPage | Admin và quyền tương ứng |
| `/admin/operations` | AdminOperationsPage | Admin và quyền tương ứng |
| `/admin/site-settings` | AdminSiteSettingsPage | Admin và quyền tương ứng |
| `/admin/ai-tools` | AdminAiToolsPage | Admin và quyền tương ứng |
| `/admin/flood-risk` | AdminFloodRiskPage | Admin và quyền tương ứng |
| `/admin/module-hub` | AdminModuleHubPage | Admin và quyền tương ứng |
| `/admin/audit` | AuditLogPage | Admin và quyền tương ứng |
| `/admin/account` | AccountPage | Admin và quyền tương ứng |
| `*` | Navigate | Đường dẫn dự phòng |

## Chức năng lồng trong màn hình

- Trang /chat có ba khung: trò chuyện, lịch trình và bản đồ. Màn hình hẹp đổi khung bằng ba nút ở trên. Một ngày có 2 lịch để chọn, 2 hoặc 3 ngày có một chuyến trọn vẹn. Xem docs/product/M3-tro-ly.md.
- Trang /planner có hai bộ xếp lịch. Chuyến mới trong một ngày hỏi gu của khách rồi hiện 5 phương án. Chuyến nhiều ngày, lịch đã lưu đang sửa và chuyến chuyển từ chat nhiều ngày sang dùng bộ cũ.
- Mở /chat từ nút "Sửa bằng chat" của một lịch đã lưu thì trang dùng ChatPage: thẻ "Trợ lý hiểu là", 5 phương án và bản xem trước mỗi lần sửa. Khách bấm "Áp dụng" rồi mới lưu được.
- Trang /itinerary/:id, /shared/:token và /collaborate/:token hiện cả điểm ghé tự do, kèm giá hoặc "Chưa rõ giá". Nút giữ chỗ chỉ có ở điểm có ca.
- Trang /admin/content, tab "Kiểm duyệt", duyệt nguồn chính thức: bảng giá trị đang có và giá trị đề xuất.
- Bộ lọc và tìm kiếm ở danh mục địa điểm, trải nghiệm và cẩm nang. Văn hóa là nhóm nội dung. Kiểm tra slot ở màn trải nghiệm và đặt chỗ từ lịch trình, lịch khởi hành ở Portal đối tác. H3 và lớp dữ liệu nằm trong các công cụ bản đồ.
- Trang yêu thích độc lập, trang văn hóa độc lập và màn hình thanh toán du khách độc lập là đề xuất mở rộng. Chưa khai báo thêm route hay backend mới cho những đề xuất này.
- Bằng chứng QA phân biệt đường dẫn động có dữ liệu với trường hợp thiếu mã, token sai hoặc tài khoản chưa gắn tổ chức. Màn hình chuyển hướng theo vai trò không có giao diện riêng cần chụp.
