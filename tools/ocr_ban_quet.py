"""Nhận dạng chữ (OCR) cho PDF bản quét trong thư mục tai-lieu-phap-ly/.

Tệp PDF gốc KHÔNG bị sửa. Kết quả ghi ra tệp phụ tai-lieu-phap-ly/ocr/<tên-file>.json
để website tách từng Điều và nạp vào Thanh tìm kiếm, Trợ lý AI.

Cần cài: Tesseract OCR có gói tiếng Việt (vie) và Poppler (pdftoppm).
  Windows: cài Tesseract từ https://github.com/UB-Mannheim/tesseract/wiki (chọn thêm Vietnamese),
           cài Poppler rồi thêm thư mục bin vào PATH.

Cách dùng:
  python tools/ocr_ban_quet.py "tai-lieu-phap-ly/Ten-van-ban.pdf"
  python tools/ocr_ban_quet.py "tai-lieu-phap-ly/Ten-van-ban.pdf" --dpi 300   (bản quét mờ)

Sau đó thêm trường "ocr": "ocr/<tên-file>.json" cho văn bản đó trong danh-muc.json.
"""
import argparse, json, os, re, subprocess, sys, tempfile, unicodedata

HEADING = re.compile(
    r"^[_\-—–|l\.'\"‘’`\s]{0,4}(?:Điều|Điêu|Điểu|Điệu|Diều|Đều|Điễu|Diéu|Ðiều)\s+(T?)(\d{1,3}[a-zđ]?)\s*([\.\:,]?)\s*(.*)$"
)


def clean_line(line):
    line = unicodedata.normalize("NFC", line).strip()
    m = HEADING.match(line)
    if m:
        num = ("7" if m.group(1) else "") + m.group(2)  # OCR hay đọc nhầm số 7 thành chữ T
        sep, rest = m.group(3), m.group(4).strip()
        # Chỉ chuẩn hóa dòng tiêu đề Điều ("Điều 5. Tên điều" hoặc "Điều 5" đứng một mình), không động vào câu viện dẫn
        if not rest or (sep and rest[0].isupper()):
            return f"Điều {num}. {rest}".rstrip()
    return line


def page_lines(text):
    return [l for l in (clean_line(x) for x in text.splitlines()) if l]


def ocr_pdf(pdf, dpi=200, lang="vie", txt_dir=None):
    n = int(re.search(r"Pages:\s+(\d+)", subprocess.check_output(["pdfinfo", pdf]).decode()).group(1))
    pages = []
    with tempfile.TemporaryDirectory() as tmp:
        for p in range(1, n + 1):
            cached = os.path.join(txt_dir, f"{p:04d}.txt") if txt_dir else None
            if cached and os.path.exists(cached):
                text = open(cached, encoding="utf8").read()
            else:
                base = os.path.join(tmp, "p")
                subprocess.check_call(["pdftoppm", "-f", str(p), "-l", str(p), "-r", str(dpi), "-gray", "-png", pdf, base])
                img = next(os.path.join(tmp, f) for f in os.listdir(tmp) if f.endswith(".png"))
                text = subprocess.check_output(["tesseract", img, "-", "-l", lang, "--psm", "4"], stderr=subprocess.DEVNULL).decode("utf8")
                os.remove(img)
            pages.append(page_lines(text))
            print(f"  trang {p}/{n}", end="\r", flush=True)
    print()
    return pages


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--txt-dir", help="dùng lại kết quả OCR từng trang đã có (0001.txt, 0002.txt…)")
    a = ap.parse_args()
    pages = ocr_pdf(a.pdf, a.dpi, txt_dir=a.txt_dir)
    out_dir = os.path.join(os.path.dirname(a.pdf), "ocr")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, os.path.splitext(os.path.basename(a.pdf))[0] + ".json")
    data = {
        "_ghi_chu": "Chữ nhận dạng tự động (OCR) từ PDF bản quét. Có thể sai dấu, sai chữ; khi trích dẫn phải đối chiếu trang sách gốc.",
        "engine": "tesseract-vie",
        "file": os.path.basename(a.pdf),
        "numPages": len(pages),
        "pages": pages,
    }
    with open(out, "w", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    arts = sum(1 for p in pages for l in p if l.startswith("Điều ") and re.match(r"Điều \d+[a-zđ]?\. ", l + " "))
    print(f"Đã ghi {out}: {len(pages)} trang, khoảng {arts} dòng tiêu đề Điều")


if __name__ == "__main__":
    sys.exit(main())
