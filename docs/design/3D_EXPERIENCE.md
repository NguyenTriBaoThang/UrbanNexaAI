# Bản đồ và trải nghiệm không gian

## Phạm vi

Kiểm kê 9 GLB, tạo bản xem trước cho sáu địa danh thuộc tập thử nghiệm trong NOTICE. Không thay tệp gốc hoặc suy ra tọa độ từ hình khối. Không phân phối thêm ba mô hình còn lại trong bộ ảnh bìa. Khi dùng ngoài phạm vi hiện có cần đối chiếu lại quyền khai thác tài sản Meshy theo thỏa thuận của dự án.

| Địa danh | ID | Gốc, byte | Bản nhẹ, byte | Tam giác sau rút gọn |
|---|---|---:|---:|---:|
| Bitexco | bitexco | 48.332.468 | 1.623.232 | 54.999 |
| Landmark 81 | landmark81 | 36.652.672 | 1.748.752 | 55.000 |
| Nhà hát Thành phố | nhahatthanhpho | 79.414.552 | 1.838.700 | 54.995 |
| Dinh Độc Lập | dinhdoclap | 80.230.936 | 2.509.544 | 55.000 |
| Nhà thờ Đức Bà | nhathoducba | 95.414.660 | 1.858.044 | 54.994 |
| Chợ Bến Thành | chobenthanh | 100.630.128 | 1.849.872 | 55.000 |

Số liệu đọc từ tệp. Tạo bản xem trước ngoại tuyến bằng glTF Transform, weld, MeshoptSimplifier với tỷ lệ nhỏ hơn giữa 0,18 và 55.000 chia cho số mặt, sai số 0,012. Sau prune, lượng tử hóa tọa độ 14 bit, pháp tuyến 10 bit, UV 12 bit. Texture JPEG 4:4:4 chất lượng 82, cạnh tối đa 768 px. Quy trình này có mất chi tiết, chỉ dùng cho tài sản đã xem trước. Các vật liệu trong suốt cần giữ alpha khi xử lý bộ khác.

## Render và điều khiển

- Poster ban đầu là ảnh thật. Khi kích hoạt, import động Exhibit, tải một GLB, căn giữa theo Box3 và chuẩn hóa kích thước **chỉ trong khung trưng bày**. Màu sáng và tối mô phỏng đèn, không gắn với giờ mặt trời.
- Nền thành phố dùng thành phần MapGL3DHero có sẵn. Dùng bản nhẹ khi URL khớp mô hình mặc định. Ưu tiên tài sản hiệu chỉnh từ quản trị. Liên kết mang ID mở /map-3d và kiểm tra ID trước khi chọn. Quyền sử dụng GPS vẫn cần xác nhận trên giao diện.
- Globe lấy bờ biển Natural Earth tỉ lệ 1:110 triệu, rút gọn tọa độ 3 chữ số. Dùng tọa độ từ DEFAULT_CALIBRATIONS để đánh dấu khu vực. Không diễn giải vị trí trên quả địa cầu thành lối vào công trình hay dữ liệu ranh giới. [Điều khoản Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/).
- Camera phối cảnh, ánh sáng bầu trời và hai đèn định hướng. Tỉ lệ pixel bị giới hạn 1 hoặc 1,65 theo thiết bị. Giữ frustum culling mặc định. OrbitControls cho chuột, nút quay cho bàn phím và điện thoại. Hủy yêu cầu cũ, bỏ observer, giải phóng geometry, material, texture, controls, renderer và canvas khi đóng.
- Không có WebGL hoặc tải lỗi sẽ hiện ảnh tĩnh. Khi thiếu nền Goong, giữ các lớp Leaflet và hiện thông báo. Các tuyến minh họa sẵn có trong DigitalTwinWorkspace được ghi rõ là mô phỏng. Tìm tuyến thực trong /directions.

## Giới hạn

Chưa cung cấp mô hình địa hình có cao độ, ảnh bưu thiếp xuất tệp, camera bay xuyên phố tự động mới, sương theo thời tiết, WebGPU hay hiệu ứng độ sâu trường ảnh. Khung trưng bày có phối cảnh và thay đổi góc theo cuộn. Tuyến thực vẫn dùng công cụ bản đồ của dự án. Không chuyển các đường minh họa thành chỉ đường.

Xem [ảnh thử từng mô hình](../../assets/redesign/studio) và [báo cáo QA](../../VISUAL_QA_REPORT.md).
