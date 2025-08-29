# ScoShow Background Library Management System

## 🆕 Tính năng mới đã được triển khai

### 📚 Quản lý thư viện ảnh nền

#### 1. Client (ScoShow_Client_Debug.exe)
- **Dropdown chọn thư viện**: Tự động quét và hiển thị các thư viện ảnh nền có sẵn
- **Auto-detection**: Tự động phát hiện thư mục `background` và các thư viện con
- **Manual selection**: Cho phép chọn thư mục ảnh nền thủ công
- **Download from remote**: Nhận thư viện ảnh nền từ Remote

#### 2. Remote (ScoShow_Remote_Super.exe)
- **Tab "📚 Libraries"**: Giao diện quản lý thư viện ảnh nền
- **Library scanning**: Quét và hiển thị danh sách thư viện có sẵn
- **Send to clients**: Gửi danh sách thư viện và dữ liệu thư viện đến Client
- **Add/Remove libraries**: Thêm và xóa thư viện ảnh nền

### 🔄 Workflow mới

1. **Remote quét thư viện**: Tự động phát hiện các thư mục chứa ảnh nền hợp lệ
2. **Gửi danh sách**: Remote gửi danh sách thư viện đến Client
3. **Client chọn**: Client chọn thư viện muốn tải về
4. **Transfer**: Remote gửi dữ liệu thư viện (được mã hóa base64) đến Client
5. **Auto-apply**: Client tự động áp dụng thư viện mới được tải về

### 📋 Cấu trúc thư viện hợp lệ

Mỗi thư viện ảnh nền phải chứa ít nhất 3 file:
- `00.jpg/png` - Màn hình chờ
- `01.jpg/png` - Màn hình ranking
- `02.jpg/png` - Màn hình final

### 🔧 MQTT Topics mới

- `library_management` - Quản lý thư viện (gửi danh sách, yêu cầu)
- `library_transfer` - Truyền dữ liệu thư viện
- `library_response` - Phản hồi về việc truyền thư viện

### ✅ Kiểm tra hoạt động

1. **Khởi động Remote**: Mở tab "📚 Libraries", nhấn "🔍 Scan Libraries"
2. **Thêm thư viện**: Sử dụng "➕ Add Library" để thêm thư mục ảnh nền mới
3. **Gửi danh sách**: Nhấn "📋 Send Library List" để gửi đến Client
4. **Client tải về**: Trong Client, chọn thư viện từ dropdown "Remote Background Libraries"
5. **Test**: Client sẽ tự động tải và áp dụng thư viện mới

### 🎯 Lưu ý quan trọng

- Client và Remote cần kết nối MQTT để trao đổi dữ liệu
- Thư viện được lưu trong thư mục có prefix `bg_` ở Client
- File được mã hóa base64 khi truyền qua MQTT
- UI tự động cập nhật khi có thư viện mới

## 🚀 Cách sử dụng

### Tại Remote:
1. Mở tab "📚 Libraries"
2. Nhấn "🔍 Scan Libraries" để quét thư viện
3. Chọn thư viện muốn gửi
4. Nhấn "📥 Send Selected Library"

### Tại Client:
1. Mở cửa sổ Client
2. Chọn thư viện từ dropdown "Remote Background Libraries"
3. Nhấn "📥 Download Selected Library"
4. Chờ tải về và tự động áp dụng

## 🔧 Troubleshooting

- **Không thấy thư viện**: Kiểm tra cấu trúc thư mục (cần có 00, 01, 02)
- **Không tải được**: Kiểm tra kết nối MQTT
- **Lỗi transfer**: Kiểm tra kích thước file (không quá lớn)
