# Thư mục tài liệu pháp lý của website

Thư mục này do công cụ `tools/xu-ly-hang-loat.py` tạo và quản lý. **Không chép file trực tiếp vào đây.**

| Thư mục / tệp | Nội dung | Khi nào website tải |
|---|---|---|
| `danh-muc.json` | Tên, số hiệu, chuyên đề, số trang, số Điều của mọi văn bản | Khi mở trang (nhẹ, khoảng 0,3 KB mỗi văn bản) |
| `chi-muc.json` | Tiêu đề từng Điều của mọi văn bản, phục vụ tìm kiếm nhanh | Khi bấm vào ô tìm kiếm hoặc Trợ lý AI |
| `sach/` | Bản đọc PDF nhẹ cho sách lật trang | Khi bấm mở cuốn sách đó |
| `dieu/` | Toàn văn từng Điều của một văn bản | Khi mở kết quả tìm kiếm hoặc sách đó |
| `goc/` | Bản gốc PDF (chỉ khi không quá 10 MB) cho nút tải về | Khi bấm tải về |

## Thêm văn bản mới (Windows)

**Lần đầu:** chạy `cai-dat-cong-cu.bat` ở thư mục website. Cần có:
- Python: https://www.python.org/downloads/ (khi cài, tick ô *Add python.exe to PATH*).
- Microsoft Word, để chuyển file Word. Nếu không có Word thì cài LibreOffice.
- Tesseract OCR (chọn thêm gói *Vietnamese*), chỉ cần khi có PDF bản quét: https://github.com/UB-Mannheim/tesseract/wiki

**Mỗi đợt văn bản:**
1. Gom file vào một thư mục. Nhận các loại: `.docx`, `.doc`, `.pdf`. Có thể chia thư mục con theo chuyên đề, ví dụ `Lâm nghiệp`, `Đất đai`, `Tài nguyên môi trường`, `Hình sự`, `Thuế tài chính`, `Doanh nghiệp`, `Nghiệp vụ`. Văn bản trong thư mục con sẽ được gán đúng chuyên đề đó.
2. Kéo thả thư mục đó vào file `xu-ly-van-ban.bat`.
3. Công cụ tự xử lý. Khi xong, Excel mở file **`bao-cao-kiem-tra.xlsx`**:
   - **ĐỎ**: phải xem. Văn bản có thể thiếu Điều, tách sai, chữ lỗi phông hoặc trùng số hiệu.
   - **VÀNG**: nên xem. Gồm bản quét (chữ do máy nhận dạng), thiếu số hiệu, chuyên đề do máy đoán.
   - **XANH**: đạt.
4. Sửa các cột có tiêu đề xanh dương nếu cần: tên, tên ngắn trên bìa, số hiệu, năm, chuyên đề, link tải bản gốc. Muốn gỡ văn bản thì đánh `x` ở cột *Xóa khỏi web*. Lưu file, đóng Excel, rồi chạy `ap-dung-bao-cao.bat`.
5. Đưa lên GitHub bằng GitHub Desktop: *Commit* rồi *Push*.

Chạy lại cùng thư mục thì file đã xử lý và không đổi sẽ được bỏ qua, nên có thể làm theo từng đợt 20–30 văn bản. Phần đã sửa trong Excel được giữ nguyên khi chạy lại. Văn bản đã gỡ khỏi web sẽ không bị đưa lên lại.

## Công cụ tự làm gì với từng loại file

- **Word (.docx, .doc):** xóa dòng quảng cáo của trang tải văn bản (Thư viện pháp luật, LuatVietnam…), chấp nhận các chỉnh sửa đang theo dõi (track changes), chuyển sang PDF làm bản đọc, rồi lấy chữ chính xác 100%.
- **PDF có lớp chữ:** lấy chữ trực tiếp. Trang nào là ảnh quét thì nhận dạng riêng trang đó. Nếu lớp chữ bị lỗi phông thì nhận dạng lại cả văn bản.
- **PDF bản quét:** nhận dạng chữ (OCR) song song trên các nhân CPU. Bản quét độ phân giải thấp được phóng to mượt trước khi nhận dạng. Tiêu đề Điều bị đọc sai số (ví dụ `Điều ã0.`) được tự sửa khi khớp thứ tự với Điều liền trước và liền sau. Ảnh trong bản đọc được hạ về 150 dpi cho nhẹ.
- **Kiểm tra:** đếm số Điều, tìm Điều bị thiếu hoặc trùng, đo tỉ lệ chữ tiếng Việt hợp lệ (phát hiện phông cũ TCVN3/VNI), độ tin cậy OCR, số hiệu trùng giữa các văn bản, dung lượng bản đọc.

## Lưu ý

- **File Word dùng phông cũ (.VnTime, VNI-Times)** sẽ bị đánh dấu ĐỎ. Cách sửa: mở bằng Word, dùng Unikey (Công cụ, chuyển mã TCVN3 sang Unicode), lưu lại, rồi chạy xử lý lại.
- **Bản gốc PDF trên 10 MB** không đưa lên web, vì GitHub Pages giới hạn khoảng 1 GB. Nút tải về sẽ dùng bản đọc. Muốn cho tải bản gốc thì đưa file lên Google Drive, rồi dán link vào cột *Link tải bản gốc*.
- `bao-cao-kiem-tra.xlsx` và thư mục `.bo-nho-tam/` chỉ nằm trên máy anh, không đưa lên web.
- Các lệnh khác: `python tools/xu-ly-hang-loat.py --help`.
