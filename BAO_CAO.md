# BÁO CÁO TỔNG QUAN
## Hệ Thống Phân Ca & Quản Trị Nhân Sự F&B — Hùng Vương Concert

**Dự án:** Gây quỹ F&B — THPT Chuyên Hùng Vương  
**Tên ứng dụng:** Auto-Schedule-Shifts  
**Ngày lập báo cáo:** 31/08/2026  
**Phiên bản:** 1.0

---

## Mục lục

1. [Giới thiệu dự án](#1-giới-thiệu-dự-án)
2. [Mục tiêu & phạm vi](#2-mục-tiêu--phạm-vi)
3. [Kiến trúc hệ thống](#3-kiến-trúc-hệ-thống)
4. [Luồng hoạt động](#4-luồng-hoạt-động)
5. [Thuật toán tối ưu hóa](#5-thuật-toán-tối-ưu-hóa)
6. [Chức năng chi tiết](#6-chức-năng-chi-tiết)
7. [Dữ liệu đầu vào & đầu ra](#7-dữ-liệu-đầu-vào--đầu-ra)
8. [Giao diện người dùng](#8-giao-diện-người-dùng)
9. [Quy trình HR & quản lý rủi ro](#9-quy-trình-hr--quản-lý-rủi-ro)
10. [Kết quả kiểm thử](#10-kết-quả-kiểm-thử)
11. [Đánh giá & hạn chế](#11-đánh-giá--hạn-chế)
12. [Hướng phát triển](#12-hướng-phát-triển)
13. [Hướng dẫn triển khai](#13-hướng-dẫn-triển-khai)

---

## 1. Giới thiệu dự án

**Auto-Schedule-Shifts** là hệ thống web tự động lập lịch trực ca cho dự án gây quỹ F&B tại THPT Chuyên Hùng Vương. Ứng dụng giải quyết bài toán phân bổ **50 thành viên** vào **70 ca trực** trong tuần, bao gồm hai kênh vận hành chính:

- **Ca trong (Phòng Thanh Niên):** Trực tại Phòng Thanh Niên trong trường, hoạt động liên tục từ 7:00 đến 17:00 mỗi ngày, chia thành 5 khung giờ cố định.
- **Ca ngoài (Điểm bán ngoài):** Phân bổ nhân sự đến các quán café và điểm bán ngoài khu vực, thường vào cuối tuần (Thứ 7, Chủ Nhật).

Thay vì xếp lịch thủ công — vốn tốn nhiều thời gian và dễ xảy ra xung đột — hệ thống sử dụng **Google OR-Tools CP-SAT** (Constraint Programming SAT Solver) để tìm phương án phân ca tối ưu trong vài giây, đồng thời đảm bảo tuân thủ các ràng buộc nghiệp vụ và quy trình quản trị nhân sự.

---

## 2. Mục tiêu & phạm vi

### 2.1. Mục tiêu chính

| STT | Mục tiêu | Cách thực hiện |
|-----|----------|----------------|
| 1 | Không để phòng trống | Ràng buộc cứng: mỗi ca phải đủ định mức Trực Chính + Dự Phòng |
| 2 | Tôn trọng lịch rảnh | Chỉ xếp ca khi thành viên đăng ký rảnh trong khảo sát |
| 3 | Công bằng phân bổ | Hàm mục tiêu cân bằng số ca giữa các thành viên |
| 4 | Chống trùng ca | Một người không thể trực 2 nơi cùng khung giờ |
| 5 | Ưu tiên cam kết | Thưởng điểm cho khung giờ thành viên cam kết chắc chắn |
| 6 | Ứng biến ca vắng | Ma trận dự phòng + quy trình thay thế nhanh |
| 7 | Báo cáo chuyên nghiệp | Xuất Excel 6 sheet có định dạng màu sắc chuẩn HR |

### 2.2. Phạm vi hệ thống

- Quản lý lịch trực tuần cho tối đa 50+ thành viên
- Hỗ trợ 70 ca trực (35 ca trong + 35 ca ngoài từ master list)
- Cho phép thêm ca ngoài tùy chỉnh (quán café, điểm bán mới)
- Tích hợp nạp dữ liệu từ Excel, CSV và Google Sheets
- Xuất báo cáo Excel và xem trước trên web
- Ghi nhận sự cố ca vắng và gợi ý nhân sự thay thế

### 2.3. Đối tượng sử dụng

- **Ban Nhân sự / Ban Sự kiện:** Lập lịch, điều chỉnh tham số, xuất báo cáo
- **Trưởng ca:** Xem lịch, xử lý ca vắng, tra cứu dự phòng
- **Thành viên:** Cung cấp lịch rảnh qua Google Form (dữ liệu đầu vào)

---

## 3. Kiến trúc hệ thống

### 3.1. Sơ đồ tổng quan

```
┌─────────────────────────────────────────────────────────────┐
│                    Giao diện Web (Flask)                     │
│              index.html + app.js + style.css                 │
└──────────────────────────┬──────────────────────────────────┘
                           │ REST API (15+ endpoints)
┌──────────────────────────▼──────────────────────────────────┐
│                         app.py                               │
│  ├── /api/schedule/run        → Chạy tối ưu hóa             │
│  ├── /api/upload-data         → Nạp Excel / Google Sheets   │
│  ├── /api/contingency/*       → Ca vắng & backup            │
│  ├── /api/schedule/export     → Tải file Excel              │
│  └── /api/preview             → Xem trước 6 sheet           │
└──────────┬───────────────────────┬──────────────────────────┘
           │                       │
┌──────────▼──────────┐  ┌─────────▼──────────┐
│  scheduler_engine   │  │  excel_exporter     │
│  (OR-Tools CP-SAT)  │  │  (openpyxl)         │
└──────────┬──────────┘  └────────────────────┘
           │
┌──────────▼──────────┐
│  data_loader        │
│  (pandas, numpy)    │
└─────────────────────┘
```

### 3.2. Cấu trúc module

| File | Vai trò | Công nghệ |
|------|---------|-----------|
| `app.py` | Flask web server, REST API, quản lý trạng thái runtime | Flask |
| `scheduler_engine.py` | Mô hình CP-SAT, audit, ma trận dự phòng | OR-Tools |
| `data_loader.py` | Đọc Excel, Google Sheets, parse khảo sát, heatmap | pandas, numpy |
| `excel_exporter.py` | Xuất 6 sheet Excel có styling chuyên nghiệp | openpyxl |
| `risk_and_hr_protocols.py` | Quy trình HR & ma trận rủi ro (Nhiệm vụ 2) | Python |
| `run_cli.py` | Chạy phân ca từ terminal (không cần web) | argparse |
| `templates/index.html` | Giao diện chính 7 tab | HTML5 |
| `static/js/app.js` | Logic frontend, gọi API | JavaScript |
| `static/css/style.css` | Giao diện dark theme | CSS3 |
| `tests/test_scheduler.py` | Unit test cho solver & export | unittest |

### 3.3. Công nghệ sử dụng

| Thành phần | Công nghệ | Phiên bản tối thiểu |
|------------|-----------|---------------------|
| Ngôn ngữ lập trình | Python | 3.9+ |
| Web framework | Flask | 3.0+ |
| Bộ giải tối ưu | Google OR-Tools (CP-SAT) | 9.8+ |
| Xử lý dữ liệu | pandas, numpy | 2.0+, 1.24+ |
| Xuất báo cáo | openpyxl | 3.1+ |
| Frontend | HTML5, CSS3, Vanilla JS | — |
| Font & Icons | Plus Jakarta Sans, Font Awesome 6 | — |

---

## 4. Luồng hoạt động

### 4.1. Quy trình tổng thể

```
[1] Thu thập khảo sát (Google Form)
         │
         ▼
[2] Nạp dữ liệu (Excel / Google Sheets / CSV)
         │
         ▼
[3] Parse lịch rảnh & cam kết từng thành viên
         │
         ▼
[4] Khởi tạo mô hình CP-SAT với ràng buộc nghiệp vụ
         │
         ▼
[5] Giải bài toán (timeout 15 giây)
         │
         ├── Không tìm được nghiệm → Báo lỗi, điều chỉnh tham số
         │
         ▼
[6] Phân vai: Trực Chính / Dự Phòng / Trưởng ca
         │
         ▼
[7] Audit tự động (xung đột, lịch rảnh, phòng trống, quá tải)
         │
         ▼
[8] Xuất Excel 6 sheet + hiển thị trên Web Dashboard
         │
         ▼
[9] Vận hành tuần → Xử lý ca vắng nếu phát sinh
```

### 4.2. Luồng xử lý ca vắng

1. Trưởng ca phát hiện thành viên vắng (đi trễ, xin nghỉ, vắng đột xuất)
2. Hệ thống tra cứu **ma trận dự phòng** theo mã ca
3. Gợi ý danh sách ứng viên thay thế (ưu tiên Đội ứng biến linh hoạt)
4. Trưởng ca chọn người thay thế → hệ thống cập nhật lịch
5. Ghi nhận sự cố vào nhật ký (incident log)
6. Tự động xuất lại file Excel cập nhật

---

## 5. Thuật toán tối ưu hóa

### 5.1. Mô hình toán học

Bài toán được mô hình hóa dưới dạng **Constraint Programming (CP-SAT)**:

- **Biến quyết định:** `x[i, s] ∈ {0, 1}` — thành viên `i` được phân vào ca `s` hay không
- **Miền:** `i ∈ {1..N}` (thành viên), `s ∈ {1..M}` (ca trực)
- **Mục tiêu:** Tối đa hóa tổng điểm (phạt thiếu người, thưởng cam kết, công bằng, giao thông)

### 5.2. Ràng buộc cứng (Hard Constraints)

| # | Ràng buộc | Mô tả | Công thức |
|---|-----------|-------|----------|
| HC1 | Lịch rảnh | Không xếp ca khi thành viên bận | `x[i,s] = 0` nếu không rảnh |
| HC2 | Không trùng ca | Một người không trực 2 nơi cùng giờ | `Σ x[i,s] ≤ 1` per (ngày, slot) |
| HC3 | Giới hạn ca/ngày | Tối đa 2 ca/ngày/người | `Σ x[i,s] ≤ 2` per (ngày) |
| HC4 | Định mức nhân sự | Mỗi ca đủ số người Chính + DP | `Σ x[i,s] = required_count` |
| HC5 | Giới hạn ca/tuần | Min/max ca theo khả năng từng người | `min ≤ Σ x[i,s] ≤ max` |

### 5.3. Hàm mục tiêu (Soft Objectives)

| Trọng số | Tiêu chí | Mục đích |
|----------|----------|----------|
| −1200 | Thiếu người (ca trong) | Phạt nặng khi Phòng Thanh Niên thiếu nhân sự |
| −800 | Thiếu người (ca ngoài) | Phạt nhẹ hơn cho điểm bán ngoài |
| +15 | Cam kết chắc chắn | Ưu tiên xếp đúng khung giờ đã cam kết |
| −8 | Công bằng phân bổ | Giảm chênh lệch số ca giữa các thành viên |
| +3 | Giao thông | Ưu tiên người có xe máy cho ca sáng 7h–9h |

### 5.4. Thông số solver

| Tham số | Giá trị |
|---------|---------|
| Thuật toán | Google OR-Tools CP-SAT |
| Timeout | 15 giây |
| Số worker | 4 threads |
| Kết quả chấp nhận | OPTIMAL hoặc FEASIBLE |

### 5.5. Phân vai sau khi giải

Sau khi solver tìm được nghiệm, hệ thống tự động:

1. **Sắp xếp ưu tiên:** Thành viên cam kết → thường → standby
2. **Phân vai Chính / Dự phòng:** Theo định mức `chinh_count` và `dp_count` của từng ca
3. **Chỉ định Trưởng ca:** Ưu tiên ban Nhân sự hoặc Sự kiện trong nhóm Trực Chính

---

## 6. Chức năng chi tiết

### 6.1. Module tối ưu hóa lịch trực

- Chạy solver với tham số tùy chỉnh (min/max ca, định mức Chính/DP)
- Bật/tắt ca ngoài độc lập
- Tự động chạy khi khởi động server và sau mỗi lần nạp dữ liệu mới
- Trả về kết quả gồm: lịch phân ca, thống kê thành viên, audit, ma trận dự phòng

### 6.2. Module nạp dữ liệu

| Phương thức | Định dạng | Mô tả |
|-------------|-----------|-------|
| Upload file | `.xlsx`, `.csv` | Tải file khảo sát từ máy tính |
| Google Sheets | URL công khai | Tự động export CSV và parse |
| File mặc định | `Danh_sach_dang_ky_truc_ca_50_nguoi.xlsx` | Dữ liệu mẫu 50 thành viên |

Hệ thống tự động nhận diện các cột khảo sát:
- Lịch rảnh theo 5 khung giờ (7h, 9h, 11h, 13h, 15h)
- Cam kết chắc chắn theo cùng 5 khung giờ
- Thông tin cá nhân: họ tên, ban, SĐT, phương tiện, nghề nghiệp
- Đăng ký Đội ứng biến linh hoạt (standby)

### 6.3. Module ca ngoài

- Quản lý danh sách điểm bán ngoài tùy chỉnh
- Thêm/xóa/xóa toàn bộ ca ngoài qua API
- Mỗi ca ngoài có: tên địa điểm, ngày, giờ bắt đầu/kết thúc, số Chính/DP
- Mặc định: 4 ca ngoài (Quán Café A, B, C) cuối tuần

### 6.4. Module thống kê & heatmap

- **Heatmap 7×5:** Ma trận mật độ nhân sự rảnh theo ngày × khung giờ
- 5 mức độ mật độ (rất thấp → rất cao) với màu sắc trực quan
- Click vào ô heatmap để xem danh sách thành viên rảnh
- Thống kê theo thành viên: tổng ca, ca trong/ngoài, giờ trực, ca cam kết
- Thống kê theo ban chuyên môn

### 6.5. Module kiểm tra tính hợp lệ (Audit)

| Chỉ số | Tiêu chuẩn | Mô tả |
|--------|------------|-------|
| Xung đột trùng ca | 0 vi phạm | Không ai trực 2 nơi cùng giờ |
| Vi phạm lịch rảnh | 0 vi phạm | Tôn trọng 100% lịch đăng ký |
| Ca phòng trống | 0 ca trống | Phòng Thanh Niên luôn có người |
| Quá tải trong ngày | 0 vi phạm | Tối đa 2 ca/ngày/người |
| Fairness Score | ≥ 90/100 | Độ công bằng phân bổ ca |

### 6.6. Module xử lý ca vắng

- **Gợi ý backup:** Tìm thành viên rảnh, chưa trực ca khác, ưu tiên Đội ứng biến
- **Ghi sự cố:** 4 loại — Có mặt, Đi trễ, Xin nghỉ trước, Vắng đột xuất
- **Thay thế tự động:** Cập nhật lịch khi chọn người thay thế
- **Nhật ký sự cố:** Lưu lịch sử với timestamp, ghi chú

### 6.7. Module xuất báo cáo

- Xuất file Excel 6 sheet với định dạng màu sắc chuyên nghiệp
- Xem trước (preview) trực tiếp trên web trước khi tải
- Tự động xuất lại sau mỗi lần chỉnh sửa lịch hoặc xử lý ca vắng
- Hỗ trợ chạy CLI không cần giao diện web

---

## 7. Dữ liệu đầu vào & đầu ra

### 7.1. Dữ liệu đầu vào

#### File danh sách ca (`Danh_sach_ca.xlsx`)

| Cột | Mô tả | Ví dụ |
|-----|-------|-------|
| Mã ca | ID duy nhất | CA001 |
| Loại | Phong hoặc Ngoai | Phong |
| Thứ | Ngày trong tuần | Thứ 2 |
| Ngày | Ngày cụ thể | 01/09 |
| Điểm bán | Địa điểm | Phòng Thanh Niên |
| Bắt đầu | Giờ bắt đầu | 07:00 |
| Kết thúc | Giờ kết thúc | 09:00 |
| Số người trực | Định mức | 4 |

- Tổng: **70 ca** (35 ca trong + 35 ca ngoài)
- Sheet: `CaTruc`

#### File khảo sát thành viên

| Nhóm thông tin | Cột | Ví dụ |
|----------------|-----|-------|
| Định danh | Họ và tên, Ban, SĐT | Nguyễn Văn A, Ban Sự kiện |
| Cá nhân | Nơi sinh sống, Phương tiện, Công việc | Bình Dương, Xe máy, Học sinh |
| Lịch rảnh | 5 cột theo khung giờ | "Thứ 2, Thứ 4, Thứ 6" |
| Cam kết | 5 cột theo khung giờ | "Thứ 7" |
| Ứng biến | Đội ứng biến linh hoạt | Có / Không |

- Tổng: **50 thành viên**
- Khung giờ: 7h–9h, 9h–11h, 11h–13h, 13h–15h, 15h–17h
- 7 ngày: Thứ 2 → Chủ Nhật

### 7.2. Dữ liệu đầu ra

#### File Excel (`Lich_Truc_Toi_Uu_Hung_Vuong_Concert.xlsx`)

| # | Sheet | Nội dung | Số cột chính |
|---|-------|----------|--------------|
| 1 | **Tổng ca trực** | Tổng hợp toàn bộ lịch tuần | Mã ca, Kênh, Thứ, Giờ, Địa điểm, Trưởng ca, Nhân sự, Tình trạng |
| 2 | **ca trong** | Chi tiết Phòng Thanh Niên | Mã ca, Thứ, Giờ, Định mức, Trưởng ca, Danh sách Chính/DP |
| 3 | **ca ngoài** | Chi tiết điểm bán ngoài | Mã ca, Địa điểm, SĐT, Phương tiện, Trưởng điểm |
| 4 | **thống kê** | HR analytics | Mã TV, Tên, Ban, Tổng ca, Giờ, Ca trong/ngoài, Phân công |
| 5 | **kiểm tra ca** | Audit report | Chỉ số kiểm tra, Kết quả, Tiêu chuẩn, Đánh giá, Coverage % |
| 6 | **ca vắng** | Ma trận dự phòng | Mã ca, Nhân sự chính thức, DP ưu tiên 1/2/3 |

#### API JSON

- `/api/schedule/current` — Lịch trực đầy đủ
- `/api/preview` — Preview 6 sheet dạng JSON
- `/api/heatmap` — Ma trận heatmap
- `/api/protocols` — Quy trình HR

---

## 8. Giao diện người dùng

### 8.1. Tổng quan giao diện

- **Theme:** Dark mode chuyên nghiệp
- **Layout:** Sidebar navigation + main content area
- **Font:** Plus Jakarta Sans
- **Icons:** Font Awesome 6
- **Responsive:** Hỗ trợ desktop và tablet

### 8.2. Các tab chức năng

| Tab | Icon | Chức năng chính |
|-----|------|-----------------|
| Lịch Trực Tuần | 📅 | Xem lịch, lọc theo ngày/loại, chỉnh sửa ca, xem chi tiết thành viên |
| Tinh Chỉnh & Tối Ưu | ⚙️ | Điều chỉnh min/max ca, định mức Chính/DP, chạy lại solver |
| Ca Bán Ngoài | 🏪 | Bật/tắt ca ngoài, thêm/xóa điểm bán tùy chỉnh |
| Thống Kê & Heatmap | 📊 | Ma trận 7×5 mật độ nhân sự, bảng thống kê theo người/ban |
| Kiểm Tra Tính Hợp Lệ | 🛡️ | 5 chỉ số audit, fairness score, chi tiết vi phạm |
| Xử Lý Ca Vắng | ⏰ | Gợi ý backup, ghi sự cố, thay thế, nhật ký sự cố |
| Quy Trình HR & Rủi Ro | 📖 | 5 mục quy trình vận hành + 5 rủi ro (R01–R05) |

### 8.3. Thao tác nhanh (Topbar)

- **Nạp Dữ Liệu / Google Sheet:** Mở modal upload file hoặc dán link
- **Chạy Tối Ưu Hóa (OR-Tools):** Chạy lại solver với cấu hình hiện tại

### 8.4. Sidebar footer

- **Tải Báo Cáo Excel:** Download file 6 sheet
- **Xem Trước Preview:** Modal xem trước tất cả sheet trước khi tải

---

## 9. Quy trình HR & quản lý rủi ro

Module `risk_and_hr_protocols.py` tích hợp tài liệu vận hành (Nhiệm vụ 2):

### 9.1. Quy trình thu thập lịch rảnh

1. Thiết kế biểu mẫu khảo sát số hóa (Google Form → Sheets)
2. Phân loại đối tượng thành viên (ban, trường, đối tượng, phương tiện)
3. Khảo sát cam kết & Đội ứng biến linh hoạt
4. Chốt lịch trước 72 giờ, tự động làm sạch dữ liệu bằng Python

### 9.2. Nguyên tắc phân công

- Tối ưu hóa toán học bằng CP-SAT
- Không để phòng trống (3–5 nhân sự liên tục 7:00–17:00)
- Công bằng: 3–4 ca/tuần, tối đa 2 ca/ngày
- Tôn trọng cam kết tối đa

### 9.3. Quản lý 4 trạng thái điểm danh

| Trạng thái | Định nghĩa | Hành động |
|------------|------------|-----------|
| Có mặt đúng giờ | Trước giờ ca ≥ 10 phút | Điểm danh QR, bàn giao ca |
| Đi trễ | Sau giờ ca ≤ 15 phút | Nhắc nhở, ghi biên bản |
| Xin nghỉ trước | Báo trước ≥ 24 giờ | Tìm người đổi ca, cập nhật lịch |
| Vắng đột xuất | Báo gấp < 2 giờ | Kích hoạt quy trình ứng biến 3 bước |

### 9.4. Ma trận rủi ro vận hành

| ID | Rủi ro | Xác suất | Tác động | Phòng ngừa |
|----|--------|----------|----------|------------|
| R01 | Thiếu nhân sự (thi/ốm) | Trung bình (35%) | Cao (4/5) | Đội ứng biến 20% tổng nhân sự |
| R02 | Hư hỏng thực phẩm F&B | Thấp (15%) | Nghiêm trọng (5/5) | Thùng giữ nhiệt, kiểm tra FIFO |
| R03 | Hàng tồn / thiếu tiền lẻ | Cao (60%) | Trung bình (3/5) | Túi tiền lẻ 300k, QR thanh toán |
| R04 | Thời tiết xấu (mưa) | Trung bình (40%) | Trung bình (3/5) | Dù bạt, theo dõi dự báo 12h |
| R05 | Xung đột lịch học sinh | Trung bình (30%) | Thấp–TB (2/5) | Tính năng đổi ca ngang hàng |

---

## 10. Kết quả kiểm thử

### 10.1. Test suite

File: `tests/test_scheduler.py` — sử dụng `unittest`

| # | Test case | Mô tả | Kết quả |
|---|-----------|-------|---------|
| 1 | `test_data_loading_and_heatmap` | Load 70 ca + 50 thành viên, heatmap 7×5 | ✅ Pass |
| 2 | `test_optimization_solver_with_roles` | Solver tìm nghiệm, phân vai Chính/DP, audit 0 vi phạm | ✅ Pass |
| 3 | `test_excel_export_6_sheets` | Xuất đủ 6 sheet Excel | ✅ Pass |

### 10.2. Kết quả solver (cấu hình mặc định)

| Chỉ số | Giá trị |
|--------|---------|
| Trạng thái solver | OPTIMAL / FEASIBLE |
| Xung đột trùng ca | 0 |
| Vi phạm lịch rảnh | 0 |
| Ca phòng trống | 0 |
| Quá tải trong ngày | 0 |
| Fairness Score | ≥ 90/100 |
| Thời gian giải | < 15 giây |

### 10.3. API endpoints đã kiểm tra

| Endpoint | Method | Trạng thái |
|----------|--------|------------|
| `/api/shifts` | GET | Hoạt động |
| `/api/members` | GET | Hoạt động |
| `/api/heatmap` | GET | Hoạt động |
| `/api/schedule/run` | POST | Hoạt động |
| `/api/schedule/current` | GET | Hoạt động |
| `/api/schedule/export` | GET | Hoạt động |
| `/api/upload-data` | POST | Hoạt động |
| `/api/ca-ngoai` | GET/POST/DELETE | Hoạt động |
| `/api/contingency/suggest` | GET | Hoạt động |
| `/api/contingency/log-incident` | POST | Hoạt động |
| `/api/preview` | GET | Hoạt động |
| `/api/protocols` | GET | Hoạt động |

---

## 11. Đánh giá & hạn chế

### 11.1. Điểm mạnh

1. **Giải bài toán phức tạp nhanh chóng** — 50 người × 70 ca trong vài giây nhờ CP-SAT
2. **Giao diện web đầy đủ** — 7 tab chức năng, không cần cài phần mềm riêng
3. **Tích hợp Google Sheets** — Cập nhật khảo sát realtime, giảm nhập liệu thủ công
4. **Audit tự động** — 5 chỉ số kiểm tra đảm bảo chất lượng lịch trực
5. **Xuất Excel chuẩn HR** — 6 sheet có styling, sẵn sàng in/phân phối
6. **Quy trình ứng biến** — Ma trận dự phòng + ghi sự cố tích hợp sẵn
7. **Linh hoạt cấu hình** — Điều chỉnh tham số solver, thêm ca ngoài tùy chỉnh
8. **Hỗ trợ CLI** — Chạy phân ca từ terminal cho automation/scripting

### 11.2. Hạn chế hiện tại

| # | Hạn chế | Mức độ | Ghi chú |
|---|---------|--------|---------|
| 1 | Dữ liệu lưu trong bộ nhớ (RAM) | Trung bình | Mất dữ liệu khi restart server |
| 2 | Chưa có đăng nhập / phân quyền | Trung bình | Ai cũng truy cập được nếu biết URL |
| 3 | Chưa có thông báo tự động | Thấp | Chưa tích hợp SMS/Zalo/Telegram |
| 4 | Format Excel đầu vào cố định | Thấp | Cần đúng tên cột khảo sát |
| 5 | Single-server | Thấp | Không hỗ trợ multi-user đồng thời |

### 11.3. So sánh với phương pháp thủ công

| Tiêu chí | Thủ công (Excel) | Hệ thống tự động |
|----------|-------------------|-------------------|
| Thời gian lập lịch | 4–8 giờ | < 1 phút |
| Xung đột ca | Thường xuyên | 0 (đảm bảo bởi ràng buộc) |
| Công bằng phân bổ | Khó đánh giá | Fairness Score tự động |
| Cập nhật khi có thay đổi | Làm lại từ đầu | Chạy lại solver 1 click |
| Báo cáo | Tự format | 6 sheet tự động |
| Xử lý ca vắng | Gọi điện thủ công | Ma trận dự phòng sẵn sàng |

---

## 12. Hướng phát triển

### 12.1. Ngắn hạn

- [ ] Lưu trữ database (SQLite) thay vì bộ nhớ RAM
- [ ] Thêm trang đăng nhập cơ bản (admin / trưởng ca / thành viên)
- [ ] Validation dữ liệu đầu vào chi tiết hơn (báo lỗi từng cột)
- [ ] Thêm `requirements.txt` và hướng dẫn deploy Docker

### 12.2. Trung hạn

- [ ] Tích hợp thông báo qua Zalo OA / Telegram Bot khi ca vắng
- [ ] Module đổi ca ngang hàng giữa thành viên (self-service)
- [ ] Dashboard realtime cho Trưởng ca (WebSocket)
- [ ] Lịch sử phân ca theo tuần (so sánh các kỳ)

### 12.3. Dài hạn

- [ ] Mobile app (React Native / Flutter) cho điểm danh QR
- [ ] Tích hợp AI gợi ý phân ca dựa trên lịch sử hiệu suất
- [ ] Multi-tenant: hỗ trợ nhiều dự án / sự kiện song song
- [ ] API public cho tích hợp với hệ thống quản lý trường học

---

## 13. Hướng dẫn triển khai

### 13.1. Yêu cầu hệ thống

- Python 3.9 trở lên
- pip (package manager)
- Trình duyệt web hiện đại (Chrome, Firefox, Edge)
- RAM: tối thiểu 512 MB cho solver

### 13.2. Cài đặt

```bash
# Clone repository
git clone <repo-url>
cd Auto-Schedule-Shifts

# Cài dependency
pip install -r requirements.txt

# Đảm bảo có file dữ liệu mẫu
# - Danh_sach_ca.xlsx
# - Danh_sach_dang_ky_truc_ca_50_nguoi.xlsx
```

### 13.3. Chạy ứng dụng

**Web App (khuyến nghị):**

```bash
python app.py
```

Truy cập: **http://127.0.0.1:5000**

**CLI (dòng lệnh):**

```bash
python run_cli.py
```

**Chạy test:**

```bash
python -m unittest tests/test_scheduler.py
```

### 13.4. Cấu trúc thư mục sau triển khai

```
Auto-Schedule-Shifts/
├── app.py                          # Web server
├── scheduler_engine.py             # Bộ giải CP-SAT
├── data_loader.py                  # Đọc & parse dữ liệu
├── excel_exporter.py               # Xuất Excel
├── risk_and_hr_protocols.py        # Quy trình HR
├── run_cli.py                      # CLI runner
├── requirements.txt                # Dependencies
├── README.md                       # Tài liệu GitHub
├── BAO_CAO.md                      # Báo cáo này
├── templates/index.html            # Giao diện web
├── static/css/style.css            # Stylesheet
├── static/js/app.js                # Frontend logic
├── tests/test_scheduler.py         # Unit tests
├── reports/                        # File Excel kết quả (tự tạo)
├── Danh_sach_ca.xlsx               # 70 ca trực
└── Danh_sach_dang_ky_truc_ca_50_nguoi.xlsx  # 50 thành viên
```

---

## Kết luận

Hệ thống **Auto-Schedule-Shifts** đã hoàn thành đầy đủ các yêu cầu của dự án Hùng Vương Concert — Project F&B:

- ✅ Tự động hóa phân ca cho 50 thành viên / 70 ca trực
- ✅ Sử dụng thuật toán tối ưu CP-SAT đảm bảo 0 vi phạm
- ✅ Giao diện web 7 tab chức năng đầy đủ
- ✅ Xuất báo cáo Excel 6 sheet chuẩn HR
- ✅ Tích hợp quy trình HR & ma trận rủi ro (Nhiệm vụ 2)
- ✅ Xử lý ca vắng với ma trận dự phòng
- ✅ Hỗ trợ nạp dữ liệu từ Google Sheets
- ✅ Unit test xác nhận tính đúng đắn

Hệ thống sẵn sàng triển khai cho tuần vận hành đầu tiên của dự án gây quỹ F&B.

---

*Báo cáo được tạo tự động từ phân tích mã nguồn dự án Auto-Schedule-Shifts.*
