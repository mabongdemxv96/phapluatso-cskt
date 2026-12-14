# Thư mục tài liệu pháp lý của đơn vị

Đặt các tệp **PDF văn bản pháp luật gốc** vào thư mục này (giữ nguyên tên, không chỉnh sửa tệp).

Quy trình tự động áp dụng cho mỗi tệp:

1. **Lưu giữ nguyên trạng 100%**: tệp gốc nằm nguyên tại đây, website chỉ đọc, không ghi đè hay chuyển đổi. Người xem có thể tải đúng bản gốc về.
2. **Sách 3D lật trang**: website tự tạo một cuốn sách trên kệ 3D, hiển thị trực tiếp từng trang của chính file PDF gốc.
3. **Trích xuất toàn văn từng Điều**: website đọc lớp chữ của PDF, tách theo từng "Điều …" và nạp vào Thanh tìm kiếm kính lúp và bộ nhớ Trợ lý AI. Kết quả trích dẫn luôn là nguyên văn lấy từ file gốc, kèm số trang để đối chiếu.

## Cách thêm văn bản mới

- Chép file PDF vào thư mục này rồi commit và push lên GitHub (dùng GitHub Desktop hoặc nút *Add file → Upload files* trên trang GitHub).
- GitHub Action `Cập nhật danh mục văn bản` sẽ tự ghi tên file vào `danh-muc.json`, sau đó website tự nhận văn bản mới.
- Có thể sửa tay `danh-muc.json` để đặt tên hiển thị (`title`), số hiệu (`number`), chuyên đề (`category`: `hinh-su`, `doanh-nghiep`, `thue-tai-chinh`, `nghiep-vu`).

## PDF bản quét (không có lớp chữ)

Tệp gốc vẫn giữ nguyên. Để tra cứu được từng Điều, chạy nhận dạng chữ (OCR) một lần trên máy có cài Tesseract (gói tiếng Việt) và Poppler:

```
python tools/ocr_ban_quet.py "tai-lieu-phap-ly/Ten-van-ban.pdf"
```

Lệnh tạo tệp `tai-lieu-phap-ly/ocr/Ten-van-ban.json`. Thêm dòng `"ocr": "ocr/Ten-van-ban.json"` cho văn bản đó trong `danh-muc.json` rồi đẩy lên GitHub. Website đọc tệp này thay cho việc tải cả PDF nặng, và gắn nhãn **"Bản quét – chữ OCR"** ở mọi kết quả để người xem đối chiếu trang gốc trước khi trích dẫn.

## Giúp trang mở nhanh

- **PDF có lớp chữ:** chạy `node tools/tao-tep-trich-xuat.js "tai-lieu-phap-ly/Ten-van-ban.pdf"` (cần Node.js và `npm install pdfjs-dist@3.11.174 --no-save`), rồi thêm `"textLayer": "chu/Ten-van-ban.json"` trong `danh-muc.json`. Website đọc tệp chữ nhỏ này thay vì tải cả PDF để tách Điều.
- **PDF bản quét độ phân giải cao (trên 300 KB mỗi trang):** đặt một bản nhẹ hơn (khoảng 150 dpi) vào `ban-doc/` cùng tên, rồi thêm `"readerFile": "ban-doc/Ten-van-ban.pdf"`. Sách lật trang dùng bản nhẹ; nút tải về vẫn trả tệp gốc.
- Văn bản chưa có các tệp này vẫn chạy bình thường, chỉ chậm hơn ở lần mở đầu tiên.

## Văn bản hiện có

| Văn bản | Số hiệu | Loại tệp |
|---|---|---|
| Bộ luật Hình sự | 36/2026/QH16 | Có lớp chữ |
| Bộ luật Tố tụng hình sự | 50/2026/QH16 | Bản quét + OCR |
| Luật Tổ chức cơ quan điều tra hình sự | 35/2026/QH16 | Bản quét + OCR |
| Luật Xử lý vi phạm hành chính | 40/2026/QH16 | Có lớp chữ |
| Nghị quyết thi hành Bộ luật Hình sự | 54/2026/QH16 | Bản quét + OCR |
| Nghị quyết thi hành Bộ luật Tố tụng hình sự | 60/2026/QH16 | Bản quét + OCR |
| Nghị quyết thí điểm thu hồi tài sản không qua kết tội | 61/2026/QH16 | Bản quét + OCR |
| Nghị quyết Chương trình MTQG phòng, chống ma túy và tội phạm 2026–2035 | 53/2026/QH16 | Bản quét + OCR |

## Lưu ý về chất lượng trích xuất

- Cần PDF có **lớp chữ** (tải từ Công báo, vbpl.vn, thuvienphapluat…). PDF **ảnh chụp/scan** vẫn đọc được trong sách 3D, nhưng không trích xuất được chữ. Nếu chưa chạy OCR, website gắn nhãn "PDF ảnh scan"; xem mục PDF bản quét ở trên.
- Kết quả trích xuất được lưu đệm trong trình duyệt. Khi file thay đổi (khác kích thước hoặc mã băm), website tự trích xuất lại.
