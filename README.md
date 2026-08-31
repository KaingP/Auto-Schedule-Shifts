# Hùng Vương Concert — Hệ Thống Phân Ca & Quản Trị Nhân Sự F&B

Ứng dụng web tự động **lập lịch trực ca** cho dự án gây quỹ F&B tại THPT Chuyên Hùng Vương. Hệ thống sử dụng **Google OR-Tools CP-SAT** để tối ưu hóa phân bổ nhân sự giữa **Phòng Thanh Niên** (ca trong) và **điểm bán ngoài** (ca ngoài), đồng thời hỗ trợ xử lý ca vắng, xuất báo cáo Excel và quản lý quy trình HR.

![Python](https://img.shields.io/badge/Python-3.9+-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-Web%20API-000000?logo=flask&logoColor=white)
![OR-Tools](https://img.shields.io/badge/OR--Tools-CP--SAT-4285F4?logo=google&logoColor=white)

---

## Tính năng chính

| Module | Mô tả |
|--------|--------|
| **Tối ưu hóa lịch trực** | Thuật toán CP-SAT phân ca theo lịch rảnh, cam kết, công bằng và định mức nhân sự |
| **Ca trong & Ca ngoài** | Quản lý riêng Phòng Thanh Niên và điểm bán ngoài, chống trùng ca cùng khung giờ |
| **Nạp dữ liệu linh hoạt** | Upload Excel/CSV hoặc đồng bộ trực tiếp từ Google Sheets |
| **Heatmap thời gian rảnh** | Trực quan hóa mật độ nhân sự rảnh theo ngày × khung giờ |
| **Kiểm tra tính hợp lệ** | Audit tự động: xung đột ca, vi phạm lịch rảnh, phòng trống, quá tải |
| **Xử lý ca vắng** | Gợi ý nhân sự dự phòng, ghi nhận sự cố, thay thế nhanh |
| **Xuất Excel 6 sheet** | Báo cáo HR đầy đủ, định dạng màu sắc chuyên nghiệp |
| **Quy trình HR & Rủi ro** | Tài liệu quy trình vận hành và ma trận rủi ro tích hợp sẵn |

---

## Kiến trúc hệ thống

```
┌─────────────────────────────────────────────────────────────┐
│                    Giao diện Web (Flask)                     │
│  index.html + app.js + style.css                            │
└──────────────────────────┬──────────────────────────────────┘
                           │ REST API
┌──────────────────────────▼──────────────────────────────────┐
│  app.py                                                      │
│  ├── /api/schedule/run      → Chạy tối ưu hóa               │
│  ├── /api/upload-data       → Nạp Excel / Google Sheets     │
│  ├── /api/contingency/*     → Ca vắng & backup              │
│  └── /api/schedule/export   → Tải file Excel                │
└──────────┬───────────────────────┬──────────────────────────┘
           │                       │
┌──────────▼──────────┐  ┌─────────▼──────────┐
│  scheduler_engine   │  │  excel_exporter     │
│  (OR-Tools CP-SAT)  │  │  (openpyxl)         │
└──────────┬──────────┘  └────────────────────┘
           │
┌──────────▼──────────┐
│  data_loader        │
│  (pandas)           │
└─────────────────────┘
```

---

## Cài đặt

### Yêu cầu

- Python 3.9 trở lên
- pip

### Cài dependency

```bash
pip install flask pandas numpy openpyxl ortools
```

### Dữ liệu mẫu

Đặt hai file Excel trong thư mục gốc dự án:

| File | Mô tả |
|------|--------|
| `Danh_sach_ca.xlsx` | Danh sách 70 ca trực (sheet `CaTruc`) |
| `Danh_sach_dang_ky_truc_ca_50_nguoi.xlsx` | Khảo sát lịch rảnh 50 thành viên |

---

## Chạy ứng dụng

### Web App (khuyến nghị)

```bash
python app.py
```

Mở trình duyệt tại: **http://127.0.0.1:5000**

### CLI (dòng lệnh)

```bash
python run_cli.py
```

Tùy chọn nâng cao:

```bash
python run_cli.py \
  --shifts-file Danh_sach_ca.xlsx \
  --members-file Danh_sach_dang_ky_truc_ca_50_nguoi.xlsx \
  --output reports/Lich_Truc_Toi_Uu_Hung_Vuong_Concert.xlsx \
  --min-shifts 1 \
  --max-shifts 4 \
  --types Phong Ngoai
```

### Chạy test

```bash
python -m unittest tests/test_scheduler.py
```

---

## Cấu trúc thư mục

```
Auto-Schedule-Shifts/
├── app.py                    # Flask web server & REST API
├── scheduler_engine.py       # Bộ giải CP-SAT (OR-Tools)
├── data_loader.py            # Đọc Excel, Google Sheets, parse khảo sát
├── excel_exporter.py         # Xuất báo cáo Excel 6 sheet
├── risk_and_hr_protocols.py  # Quy trình HR & ma trận rủi ro
├── run_cli.py                # Chạy phân ca từ terminal
├── templates/
│   └── index.html            # Giao diện chính
├── static/
│   ├── css/style.css
│   └── js/app.js
├── tests/
│   └── test_scheduler.py
├── reports/                  # File Excel kết quả (tự tạo)
├── Danh_sach_ca.xlsx         # Dữ liệu ca trực
└── Danh_sach_dang_ky_truc_ca_50_nguoi.xlsx
```

---

## Thuật toán tối ưu hóa

Bài toán được mô hình hóa dưới dạng **Constraint Programming (CP-SAT)** với các ràng buộc:

### Ràng buộc cứng (Hard Constraints)

1. **Lịch rảnh** — Chỉ xếp ca khi thành viên đăng ký rảnh
2. **Không trùng ca** — Một người không thể trực 2 nơi cùng ngày & khung giờ
3. **Giới hạn ca/ngày** — Tối đa 2 ca/ngày/thành viên (có thể cấu hình)
4. **Định mức nhân sự** — Mỗi ca cần đủ số người (Chính + Dự phòng)
5. **Giới hạn ca/tuần** — Min/max ca theo khả năng của từng thành viên

### Hàm mục tiêu (Soft Objectives)

| Trọng số | Tiêu chí |
|----------|----------|
| 1200 / 800 | Phạt thiếu người (ca trong nặng hơn ca ngoài) |
| 15 | Ưu tiên khung giờ đã cam kết |
| 8 | Cân bằng số ca giữa các thành viên |
| 3 | Ưu tiên người có xe máy cho ca sáng (7h–9h) |

---

## API Endpoints

| Method | Endpoint | Mô tả |
|--------|----------|--------|
| `GET` | `/api/shifts` | Danh sách ca trực |
| `GET` | `/api/members` | Danh sách thành viên |
| `GET` | `/api/heatmap` | Heatmap thời gian rảnh |
| `POST` | `/api/upload-data` | Upload file hoặc Google Sheets URL |
| `POST` | `/api/schedule/run` | Chạy tối ưu hóa với tham số tùy chỉnh |
| `GET` | `/api/schedule/current` | Lấy lịch trực hiện tại |
| `GET` | `/api/schedule/export` | Tải file Excel |
| `GET` | `/api/preview` | Xem trước 6 sheet dạng JSON |
| `GET/POST/DELETE` | `/api/ca-ngoai` | Quản lý ca bán ngoài |
| `POST` | `/api/shift/update` | Chỉnh sửa ca thủ công |
| `GET` | `/api/contingency/suggest` | Gợi ý nhân sự thay thế |
| `POST` | `/api/contingency/log-incident` | Ghi nhận sự cố ca vắng |
| `GET` | `/api/protocols` | Quy trình HR & rủi ro |

---

## File Excel đầu ra (6 sheet)

| Sheet | Nội dung |
|-------|----------|
| **Tổng ca trực** | Toàn bộ lịch tuần, ca trong + ca ngoài |
| **ca trong** | Chi tiết Phòng Thanh Niên |
| **ca ngoài** | Chi tiết điểm bán ngoài (kèm SĐT, phương tiện) |
| **thống kê** | Phân tích HR theo thành viên & ban chuyên môn |
| **kiểm tra ca** | Báo cáo audit & chỉ số coverage |
| **ca vắng** | Ma trận dự phòng ưu tiên khi có sự cố |

---

## Định dạng dữ liệu đầu vào

### Khảo sát thành viên (Google Form / Excel)

Các cột cần có:

- Họ và tên, Ban chuyên môn, Nơi sinh sống
- Phương tiện di chuyển, Công việc hiện tại, Số điện thoại
- **Lịch rảnh** theo 5 khung giờ: `7h`, `9h`, `11h`, `13h`, `15h` (mỗi ngày trong tuần)
- **Cam kết chắc chắn** theo cùng 5 khung giờ
- Đăng ký **Đội ứng biến linh hoạt** (standby)

### Danh sách ca (`Danh_sach_ca.xlsx`)

Sheet `CaTruc` gồm: Mã ca, Loại (Phong/Ngoai), Thứ, Ngày, Điểm bán, Bắt đầu, Kết thúc, Số người trực.

---

## Giao diện Web

Ứng dụng gồm 7 tab chính:

1. **Lịch Trực Tuần** — Xem & chỉnh sửa lịch đã phân
2. **Tinh Chỉnh & Tối Ưu** — Điều chỉnh tham số solver
3. **Ca Bán Ngoài** — Thêm/xóa điểm bán ngoài tùy chỉnh
4. **Thống Kê & Heatmap** — Phân tích mật độ nhân sự rảnh
5. **Kiểm Tra Tính Hợp Lệ** — Kết quả audit tự động
6. **Xử Lý Ca Vắng & Backup** — Quy trình ứng biến khẩn cấp
7. **Quy Trình HR & Rủi Ro** — Tài liệu vận hành (Nhiệm vụ 2)

---

## Công nghệ sử dụng

| Thành phần | Công nghệ |
|------------|-----------|
| Backend | Python, Flask |
| Tối ưu hóa | Google OR-Tools (CP-SAT Solver) |
| Xử lý dữ liệu | pandas, numpy |
| Xuất báo cáo | openpyxl |
| Frontend | HTML5, CSS3, Vanilla JavaScript |
| Font & Icons | Plus Jakarta Sans, Font Awesome 6 |

---

## Giấy phép

Dự án phục vụ mục đích học tập và vận hành nội bộ **Hùng Vương Concert — Project F&B**.

---

## Tác giả

Phát triển cho dự án gây quỹ F&B, THPT Chuyên Hùng Vương.
