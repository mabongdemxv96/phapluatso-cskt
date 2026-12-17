#!/usr/bin/env python3
"""Xử lý hàng loạt văn bản pháp luật (Word / PDF có chữ / PDF bản quét) để đưa lên Không gian pháp luật số.

Mỗi văn bản được:
  1. Chuyển thành bản đọc PDF nhẹ cho sách lật trang       -> tai-lieu-phap-ly/sach/<ma>.pdf
  2. Trích chữ (Word/PDF có chữ: đọc trực tiếp; bản quét: nhận dạng OCR) và tách từng Điều
                                                            -> tai-lieu-phap-ly/dieu/<ma>.json
  3. Ghi tên, số hiệu, loại, năm, chuyên đề vào danh mục    -> tai-lieu-phap-ly/danh-muc.json
  4. Ghi tiêu đề mọi Điều vào một chỉ mục tìm kiếm gọn       -> tai-lieu-phap-ly/chi-muc.json
  5. Tự kiểm chất lượng, xuất bảng Excel để người dùng duyệt -> bao-cao-kiem-tra.xlsx (không đưa lên web)

Cách dùng (chạy trong thư mục website):
  python tools/xu-ly-hang-loat.py "D:/van-ban-moi"              xử lý mọi file trong thư mục (kể cả thư mục con)
  python tools/xu-ly-hang-loat.py --ap-dung                      áp dụng phần đã sửa trong bao-cao-kiem-tra.xlsx
  python tools/xu-ly-hang-loat.py --nap-van-ban-cu               chuyển 8 văn bản đang có sang cách lưu mới
  python tools/xu-ly-hang-loat.py "D:/van-ban-moi" --lam-lai     xử lý lại cả những file đã làm rồi

Mẹo: đặt file vào thư mục con mang tên chuyên đề (vd. "Lâm nghiệp", "Đất đai") để gán chuyên đề chính xác.
Cần: Python 3.9+, gói pymupdf python-docx openpyxl (và pywin32 trên Windows có Word).
Bản quét cần thêm Tesseract OCR có gói tiếng Việt. Word cần Microsoft Word hoặc LibreOffice.
"""
import argparse
import concurrent.futures as cf
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

GOC_WEB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
THU_MUC_TL = os.path.join(GOC_WEB, "tai-lieu-phap-ly")
DANH_MUC = os.path.join(THU_MUC_TL, "danh-muc.json")
CHI_MUC = os.path.join(THU_MUC_TL, "chi-muc.json")
BAO_CAO = os.path.join(GOC_WEB, "bao-cao-kiem-tra.xlsx")
CHAT_LUONG = os.path.join(GOC_WEB, ".bo-nho-tam", "chat-luong.json")
BO_QUA = os.path.join(GOC_WEB, ".bo-nho-tam", "da-go-khoi-web.json")  # file đã gỡ qua Excel: lần sau không đưa lại
DUOI_NHAN = {".doc", ".docx", ".rtf", ".odt", ".pdf"}

# (mã, tên hiển thị, từ khóa trong tên văn bản – đã bỏ dấu). Thứ tự = thứ tự ưu tiên khi đoán.
CHUYEN_DE = [
    ("lam-nghiep", "Lâm nghiệp", ["lam nghiep", "bao ve rung", "phat trien rung", "lam san", "kiem lam", "rung"]),
    ("dat-dai", "Đất đai", ["dat dai", "su dung dat", "thu hoi dat", "giao dat", "cho thue dat", "gia dat", "dia chinh", "do dac"]),
    ("tai-nguyen-moi-truong", "Tài nguyên – Môi trường", ["khoang san", "dia chat", "tai nguyen", "moi truong", "tai nguyen nuoc", "bien va hai dao", "da dang sinh hoc", "chat thai", "khi tuong"]),
    ("thue-tai-chinh", "Thuế – Tài chính", ["thue", "tai chinh", "ngan sach", "ke toan", "kiem toan", "ngan hang", "chung khoan", "hai quan", "phi va le phi", "hoa don", "tien te", "bao hiem"]),
    ("doanh-nghiep", "Doanh nghiệp – Đầu tư", ["doanh nghiep", "dau tu", "thuong mai", "canh tranh", "nguoi tieu dung", "hop tac xa", "pha san", "dau thau", "so huu tri tue", "quang cao", "kinh doanh"]),
    ("hinh-su", "Hình sự & VPHC", ["hinh su", "vi pham hanh chinh", "to tung", "co quan dieu tra", "toi pham", "ma tuy", "tham nhung", "thi hanh an", "rua tien", "xu phat"]),
    ("nghiep-vu", "Nghiệp vụ & Nghị quyết", []),
]
TEN_CD = {m: t for m, t, _ in CHUYEN_DE}
MA_CD_THEO_TEN = {}
for _m, _t, _ in CHUYEN_DE:
    MA_CD_THEO_TEN[_t] = _m
    MA_CD_THEO_TEN[_m] = _m

LOAI_VB = [
    ("VĂN BẢN HỢP NHẤT", "Văn bản hợp nhất"), ("THÔNG TƯ LIÊN TỊCH", "Thông tư liên tịch"), ("BỘ LUẬT", "Bộ luật"),
    ("LUẬT", "Luật"), ("NGHỊ ĐỊNH", "Nghị định"), ("THÔNG TƯ", "Thông tư"), ("NGHỊ QUYẾT", "Nghị quyết"),
    ("QUYẾT ĐỊNH", "Quyết định"), ("PHÁP LỆNH", "Pháp lệnh"), ("CHỈ THỊ", "Chỉ thị"), ("HIẾN PHÁP", "Hiến pháp"),
    ("KẾT LUẬN", "Kết luận"), ("HƯỚNG DẪN", "Hướng dẫn"), ("CÔNG VĂN", "Công văn"), ("KẾ HOẠCH", "Kế hoạch"), ("LỆNH", "Lệnh"),
]
LOAI_CO_DIEU = {"Bộ luật", "Luật", "Nghị định", "Thông tư", "Thông tư liên tịch", "Pháp lệnh", "Hiến pháp", "Văn bản hợp nhất"}

# Dòng quảng cáo / chú thích của các trang tải văn bản (bị xóa khỏi bản đọc và toàn văn)
RAC_RE = re.compile(
    r"thuvienphapluat|thư viện pháp luật|luatvietnam|hethongphapluat|lawnet\.vn|vanbanphapluat\.co|tvpl\.vn|"
    r"^(tải về|tải văn bản|lưu trữ|theo dõi văn bản|đăng nhập|bạn chưa đăng nhập|văn bản liên quan|"
    r"văn bản tiếng anh|lược đồ|nội dung mib|hiệu lực văn bản|in văn bản)$",
    re.IGNORECASE,
)


# ----------------------------- Tiện ích chung -----------------------------
def norm(s):
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if not ("\u0300" <= c <= "\u036f"))
    return s.replace("đ", "d").replace("Đ", "D").lower()


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", norm(s)).strip("-")[:60]


def sha16(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def nfc_line(s):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(s))).strip()


def ghi_json(path, data, gon=True):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        if gon:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(data, f, ensure_ascii=False, indent=1)
            f.write("\n")
    os.replace(tmp, path)


def doc_json(path, mac_dinh):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return mac_dinh


def kb(n):
    return f"{n / 1024 / 1024:.1f} MB" if n >= 1024 * 1024 else f"{max(1, round(n / 1024))} KB"


# ----------------------------- Kiểm tra chữ tiếng Việt -----------------------------
_DAU = {"\u0300", "\u0301", "\u0303", "\u0309", "\u0323"}
_VAN = set("""a ă â e ê i o ô ơ u ư y ai ao au ay âu ây eo êu ia iê iu oa oă oe oi ôi ơi ua uâ uê ui uô uơ uy ưa ưi ươ ưu yê
iêu oai oao oay oeo uây uôi uya uyê uyu ươi ươu yêu""".split())
_AM = re.compile(r"^(ngh|ng|gh|gi|kh|nh|ph|th|tr|ch|qu|[bcdđghklmnprstvx])?([aăâeêioôơuưy]{1,3})(ch|ng|nh|[cmnpt])?$")
_LA_MA = re.compile(r"^[ivxlcdm]+$")
_NGUYEN_AM = re.compile(r"[aăâeêioôơuưyàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]")


def am_tiet_hop_le(w):
    d = unicodedata.normalize("NFD", w)
    if sum(1 for c in d if c in _DAU) > 1:
        return False
    m = _AM.match(unicodedata.normalize("NFC", "".join(c for c in d if c not in _DAU)))
    if not m:
        return False
    dau, van = m.group(1) or "", m.group(2)
    if dau in ("qu", "gi"):
        return van in _VAN or van[1:] in _VAN or (dau == "gi" and van == "i")
    return van in _VAN


def ti_le_chu_chuan(text):
    """Tỉ lệ từ là âm tiết tiếng Việt hợp lệ. Phát hiện phông cũ TCVN3/VNI, lỗi mã hóa, OCR hỏng nặng."""
    tong = dat = 0
    for w in re.findall(r"[^\W\d_]+", unicodedata.normalize("NFC", text).lower()):
        if len(w) < 2 or _LA_MA.match(w) or not _NGUYEN_AM.search(w):
            continue
        tong += 1
        dat += am_tiet_hop_le(w)
    return (dat / tong if tong else 0.0), tong


# ----------------------------- Tách Điều (giống hệt js/legal-library.js) -----------------------------
SO_TRANG_RE = re.compile(r"^(trang\s*)?\d{1,4}(\s*/\s*\d{1,4})?$", re.I)
ARTICLE_RE = re.compile(r"^(Điều|Dieu)\s+(\d{1,4})([a-zđ]?)\s*[\.:]\s*(.*)$", re.I)
CHAPTER_RE = re.compile(r"^(Chương|CHƯƠNG|Phần|PHẦN)\s+([IVXLCDM]+|\d+|thứ\s+\S+)\b(.*)$")
SECTION_RE = re.compile(r"^(Mục|MỤC)\s+(\d+|[IVXLC]+)\b(.*)$")
DONG_MOI_RE = re.compile(r"^(\d{1,3}[\.\)]\s|[a-zđ]\)\s|[\-–•+]\s|Điều\s+\d|Chương\s|Mục\s|[“\"]?Điều\s)", re.I)
HOA_RE = re.compile(r"[A-ZÀ-Ỹ]")


def bo_dau_chan_trang(pages):
    n = len(pages)
    if n < 4:
        return [[l for l in p if not SO_TRANG_RE.match(l)] for p in pages]
    dem = {}
    for p in pages:
        for k in {re.sub(r"\d+", "#", norm(l)) for l in p[:3] + p[-3:]}:
            dem[k] = dem.get(k, 0) + 1
    lap = {k for k, c in dem.items() if c >= max(3, n * 0.5) and len(k) < 120}
    out = []
    for p in pages:
        out.append([l for i, l in enumerate(p) if not SO_TRANG_RE.match(l)
                    and (ARTICLE_RE.match(l) or CHAPTER_RE.match(l)  # không bao giờ bỏ dòng tiêu đề Điều/Chương
                         or not ((i < 3 or i >= len(p) - 3) and re.sub(r"\d+", "#", norm(l)) in lap))])
    return out


def dong_thanh_doan(lines):
    out = []
    for line in lines:
        if not out or DONG_MOI_RE.match(line) or re.search(r"[\.:;!?”\"]$", out[-1]):
            out.append(line)
        else:
            out[-1] += " " + line
    return "\n".join(out)


def tach_dieu(doc_id, pages):
    units, chapter, cho_ten_chuong, cur, last = [], "", False, None, -1
    mo_dau = []

    def flush():
        nonlocal cur
        if cur:
            cur["text"] = dong_thanh_doan(cur.pop("lines"))
            units.append(cur)
            cur = None

    for p_idx, lines in enumerate(pages):
        for line in lines:
            if CHAPTER_RE.match(line) and len(line) < 140:
                chapter, cho_ten_chuong = line, True
                continue
            if cho_ten_chuong:
                cho_ten_chuong = False
                if line == line.upper() and HOA_RE.search(line) and not ARTICLE_RE.match(line):
                    chapter += " – " + line
                    continue
            if SECTION_RE.match(line) and len(line) < 140 and line == line.upper():
                continue
            m = ARTICLE_RE.match(line)
            if m:
                num = int(m.group(2))
                key = norm(m.group(2) + (m.group(3) or ""))
                if cur and cur["articleKey"] == key:
                    cur["lines"].append(line)
                    continue
                if num >= last or last - num > 50:
                    flush()
                    last = num
                    label = f"{m.group(1)} {m.group(2)}{m.group(3) or ''}"
                    cur = {"id": f"{doc_id}::{slug(label)}::{len(units)}", "kind": "article", "article": label,
                           "articleKey": key, "title": (m.group(4) or "").strip(), "chapter": chapter,
                           "page": p_idx + 1, "lines": [line]}
                    continue
            if cur:
                cur["lines"].append(line)
            else:
                mo_dau.append(line)
    flush()
    if not units:
        for p_idx, lines in enumerate(pages):
            if lines:
                units.append({"id": f"{doc_id}::trang-{p_idx + 1}", "kind": "page", "article": f"Trang {p_idx + 1}",
                              "articleKey": "", "title": lines[0][:140], "chapter": "", "page": p_idx + 1,
                              "text": dong_thanh_doan(lines)})
    elif mo_dau:
        units.insert(0, {"id": f"{doc_id}::phan-mo-dau", "kind": "preamble", "article": "Phần mở đầu",
                         "articleKey": "", "title": "Căn cứ ban hành", "chapter": "", "page": 1,
                         "text": dong_thanh_doan(mo_dau)})
    return units


# ----------------------------- Thông tin văn bản -----------------------------
def chu_cai_dau_hoa(s):
    return s[:1].upper() + s[1:] if s else s


def doc_thong_tin(pages):
    dong = [l for p in pages[:2] for l in p][:80]
    gop = "\n".join(dong)
    tt = {"docType": "", "title": "", "number": "", "year": "", "date": ""}
    m = (re.search(r"(?<![\d/])(\d{1,4}/\d{4}/[A-ZĐ0-9][A-ZĐ0-9\-]*)", gop)
         or re.search(r"Số[:\s]+(\d{1,4}[/\-][A-ZĐ0-9][A-ZĐ0-9\-/]*)", gop))
    if m:
        tt["number"] = m.group(1).rstrip("-/")
    m = re.search(r"ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})", gop, re.I)
    if m:
        tt["date"] = f"{int(m.group(1)):02d}/{int(m.group(2)):02d}/{m.group(3)}"
    y = re.search(r"/(\d{4})/", tt["number"])
    tt["year"] = y.group(1) if y else (m.group(3) if m else "")
    for i, line in enumerate(dong):
        if line != line.upper() or len(line) > 160:
            continue
        for hoa, thuong in LOAI_VB:
            if line == hoa or line.startswith(hoa + " "):
                tt["docType"] = thuong
                phan = [line[len(hoa):].strip()] if line != hoa else []
                for nxt in dong[i + 1:i + 5]:
                    if re.match(r"^(căn cứ|chương|điều|theo đề nghị|quốc hội|chính phủ|phần)\b", nxt, re.I) or len(nxt) > 220:
                        break
                    if phan and nxt != nxt.upper() and phan[-1] == phan[-1].upper():
                        break
                    phan.append(nxt)
                chu = " ".join(x for x in phan if x).strip(" .;:")
                if chu and chu == chu.upper():
                    chu = chu.lower()
                if thuong in ("Bộ luật", "Luật", "Pháp lệnh"):
                    chu = chu_cai_dau_hoa(chu)          # Luật Đất đai, Bộ luật Hình sự
                elif chu[:1].isupper() and chu[1:2].islower():
                    chu = chu[:1].lower() + chu[1:]     # Nghị định quy định…, Nghị quyết về việc…
                tt["title"] = f"{thuong} {chu}".strip() if chu else thuong
                break
        if tt["docType"]:
            break
    return tt


def ten_ngan(tt):
    loai, so, nam, ten = tt.get("docType", ""), tt.get("number", ""), tt.get("year", ""), tt.get("title", "")
    if loai in ("Bộ luật", "Luật", "Pháp lệnh", "Hiến pháp"):
        return f"{ten} {nam}".strip()[:80]
    if loai and so:
        return f"{loai} {so}"
    return ten[:80]


def doan_chuyen_de(ten, thu_muc_con):
    for phan in reversed(thu_muc_con):
        p = slug(phan)
        for ma, tieu_de, _ in CHUYEN_DE:
            if p and (p == ma or p == slug(tieu_de) or p.startswith(ma) or (len(p) >= 4 and (ma.startswith(p) or slug(tieu_de).startswith(p)))):
                return ma, True
    t = " " + re.sub(r"[^a-z0-9]+", " ", norm(ten)) + " "
    for ma, _, tu in CHUYEN_DE:
        if any(f" {k} " in t for k in tu):
            return ma, False
    return "nghiep-vu", False


# ----------------------------- Chuyển Word sang PDF -----------------------------
class BoChuyenWord:
    def __init__(self):
        self.word = None
        self.soffice = None
        self.da_tim = False

    def _tim(self):
        if self.da_tim:
            return
        self.da_tim = True
        if os.name == "nt":
            try:
                import win32com.client  # noqa: F401
                self.word = "chua-mo"
            except ImportError:
                pass
        for c in [shutil.which("soffice"), shutil.which("libreoffice"),
                  r"C:\Program Files\LibreOffice\program\soffice.exe",
                  r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
                  "/Applications/LibreOffice.app/Contents/MacOS/soffice"]:
            if c and os.path.exists(c):
                self.soffice = c
                break

    def _mo_word(self):
        if self.word == "chua-mo":
            import win32com.client
            try:
                w = win32com.client.DispatchEx("Word.Application")
                w.Visible = False
                w.DisplayAlerts = 0
                self.word = w
            except Exception:
                self.word = None
        return self.word

    def chuyen(self, src, dst, dinh_dang):
        """dinh_dang: 'pdf' hoặc 'docx'."""
        self._tim()
        src, dst = os.path.abspath(src), os.path.abspath(dst)
        w = self._mo_word() if self.word else None
        if w:
            try:
                d = w.Documents.Open(src, ConfirmConversions=False, ReadOnly=True, AddToRecentFiles=False, Visible=False)
                try:
                    d.TrackRevisions = False
                    if d.Revisions.Count:
                        d.Revisions.AcceptAll()
                    if d.Comments.Count:
                        d.DeleteAllComments()
                    if dinh_dang == "pdf":
                        d.ExportAsFixedFormat(dst, 17)
                    else:
                        d.SaveAs2(dst, FileFormat=16)
                finally:
                    d.Close(False)
                return
            except Exception as e:
                print(f"    Word không chuyển được ({e}); thử LibreOffice…")
        if not self.soffice:
            raise RuntimeError("Không tìm thấy Microsoft Word (cần gói pywin32) hoặc LibreOffice để chuyển file Word")
        with tempfile.TemporaryDirectory() as out:
            subprocess.run([self.soffice, "--headless", "--norestore", "--convert-to", dinh_dang, "--outdir", out, src],
                           check=True, capture_output=True, timeout=600)
            ra = [f for f in os.listdir(out) if f.lower().endswith("." + dinh_dang)]
            if not ra:
                raise RuntimeError("LibreOffice không tạo được file " + dinh_dang)
            shutil.move(os.path.join(out, ra[0]), dst)

    def dong(self):
        if self.word not in (None, "chua-mo"):
            try:
                self.word.Quit()
            except Exception:
                pass


def lam_sach_docx(src, dst):
    """Xóa dòng quảng cáo của trang tải văn bản. Trả về (số dòng đã xóa, có theo dõi chỉnh sửa)."""
    import docx
    d = docx.Document(src)
    xoa = 0

    def don(paragraphs):
        nonlocal xoa
        for p in list(paragraphs):
            if p.text.strip() and RAC_RE.search(p.text.strip()):
                p._element.getparent().remove(p._element)
                xoa += 1

    def duyet(container):
        don(container.paragraphs)
        for t in container.tables:
            for row in t.rows:
                for cell in row.cells:
                    duyet(cell)

    duyet(d)
    for s in d.sections:
        for hf in (s.header, s.footer, s.first_page_header, s.first_page_footer):
            try:
                duyet(hf)
            except Exception:
                pass
    xml = d.element.xml
    co_sua = "<w:ins " in xml or "<w:del " in xml
    d.save(dst)
    return xoa, co_sua


# ----------------------------- PDF: trích chữ, OCR, bản đọc -----------------------------
def tim_tesseract():
    for c in [shutil.which("tesseract"), r"C:\Program Files\Tesseract-OCR\tesseract.exe",
              r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"]:
        if c and os.path.exists(c):
            return c
    return None


def trich_chu_pdf(path):
    import pymupdf
    pages, trang_trong = [], []
    with pymupdf.open(path) as doc:
        for i, page in enumerate(doc):
            lines = [nfc_line(l) for l in page.get_text("text", sort=True).splitlines()]
            lines = [l for l in lines if l and not RAC_RE.search(l)]
            if sum(len(l) for l in lines) < 30 and page.get_images():
                trang_trong.append(i)
            pages.append(lines)
    return pages, trang_trong


try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from ocr_ban_quet import clean_line as _sua_dong_ocr  # chuẩn hóa dòng "Điều …" bị OCR đọc sai
except Exception:
    _sua_dong_ocr = nfc_line


def anh_trang(doc, i, dpi):
    """Ảnh xám của trang để OCR. Bản quét độ phân giải thấp được vẽ ở độ phân giải gốc rồi phóng to mượt
    (bicubic) – nhận dạng tốt hơn hẳn so với vẽ thẳng ở độ phân giải cao."""
    import pymupdf
    from PIL import Image
    page = doc[i]
    goc = 0
    for img in page.get_images(full=True):
        try:
            for r in page.get_image_rects(img[0]):
                if r.width > 0:
                    goc = max(goc, img[2] / (r.width / 72))
        except Exception:
            pass
    nguon = max(72, int(goc)) if goc and goc < dpi * 0.8 else dpi
    pix = page.get_pixmap(dpi=nguon, colorspace=pymupdf.csGRAY)
    im = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    if nguon < dpi:
        f = dpi / nguon
        im = im.resize((round(pix.width * f), round(pix.height * f)), Image.BICUBIC)
    return im


def ocr_cac_trang(pdf, chi_so, dpi=300, so_luong=None):
    """Nhận dạng chữ các trang (chạy song song). Trả về {chỉ số trang: (dòng, độ tin cậy trung bình)}."""
    import pymupdf
    tess = tim_tesseract()
    if not tess:
        raise RuntimeError("Chưa cài Tesseract OCR (gói tiếng Việt) – cần cho PDF bản quét")
    so_luong = so_luong or max(1, (os.cpu_count() or 2) - 1)
    env = dict(os.environ, OMP_THREAD_LIMIT="1")
    kq = {}

    def chay(i, png):
        r = subprocess.run([tess, png, "-", "-l", "vie", "--psm", "4", "tsv"], capture_output=True, env=env)
        os.remove(png)
        dong, tin = {}, []
        for row in r.stdout.decode("utf-8", "replace").splitlines()[1:]:
            c = row.split("\t")
            if len(c) < 12 or c[0] != "5" or not c[11].strip():
                continue
            dong.setdefault((int(c[2]), int(c[3]), int(c[4])), []).append(c[11])
            if float(c[10]) >= 0:
                tin.append(float(c[10]))
        lines = [_sua_dong_ocr(" ".join(w)) for _, w in sorted(dong.items())]
        return i, [l for l in lines if l and not RAC_RE.search(l)], (sum(tin) / len(tin) if tin else 0)

    with tempfile.TemporaryDirectory() as tmp, pymupdf.open(pdf) as doc, cf.ThreadPoolExecutor(so_luong) as ex:
        cho = []
        for n, i in enumerate(chi_so):
            png = os.path.join(tmp, f"{i:05d}.png")
            anh_trang(doc, i, dpi).save(png)
            cho.append(ex.submit(chay, i, png))
            if len(cho) >= so_luong * 2:
                for f in cho:
                    i2, l2, t2 = f.result()
                    kq[i2] = (l2, t2)
                cho = []
            print(f"    OCR trang {n + 1}/{len(chi_so)}", end="\r", flush=True)
        for f in cho:
            i2, l2, t2 = f.result()
            kq[i2] = (l2, t2)
    print(" " * 40, end="\r")
    return kq


_UNG_VIEN = re.compile(r"^(\S{2,6})\s+([0-9A-Za-zÀ-ỹ]{1,4})\s*[\.:,]\s+(\S.*)$")
_DIEU_SACH = re.compile(r"^Điều\s+(\d{1,4})[a-zđ]?\s*[\.:]")


def _gan_dieu(w):
    """Từ đầu dòng có phải chữ "Điều" bị OCR đọc sai một chữ cái (Điền, Hiểu, Diêu…) không."""
    a, b = norm(w), "dieu"
    if len(a) != 4:
        return False
    return sum(x != y for x, y in zip(a, b)) <= 1


def sua_tieu_de_dieu(pages):
    """Sửa tiêu đề Điều bị OCR đọc sai số hoặc chữ ("Điều ã0.", "Điền 19.") khi số thứ tự khớp
    chính xác với Điều liền trước và liền sau. Trả về số dòng đã sửa."""
    vi_tri = []  # (trang, dòng, số chắc chắn hoặc None, phần tên)
    for pi, p in enumerate(pages):
        for li, l in enumerate(p):
            m = _DIEU_SACH.match(l)
            if m:
                vi_tri.append((pi, li, int(m.group(1)), None))
                continue
            m = _UNG_VIEN.match(l)
            if m and _gan_dieu(m.group(1)) and m.group(3)[:1].isupper():
                so = int(m.group(2)) if m.group(2).isdigit() else None
                vi_tri.append((pi, li, so if norm(m.group(1)) == "dieu" else None, m))
    sua = 0
    truoc = None
    for k, (pi, li, so, m) in enumerate(vi_tri):
        if m is None:
            # Tiêu đề rõ chữ "Điều" nhưng số lệch hẳn thứ tự (vd "Điều 9." giữa Điều 54 và 56)
            sau = vi_tri[k + 1][2] if k + 1 < len(vi_tri) else None
            if (truoc is not None and so != truoc + 1 and sau == truoc + 2
                    and re.match(r"^Điều\s+\d{1,4}\s*[\.:]\s+[A-ZĐÀ-Ỹ]", pages[pi][li])):
                pages[pi][li] = re.sub(r"^Điều\s+\d{1,4}", f"Điều {truoc + 1}", pages[pi][li])
                so = truoc + 1
                vi_tri[k] = (pi, li, so, None)
                sua += 1
            truoc = so
            continue
        j = next((t for t in range(k + 1, len(vi_tri)) if vi_tri[t][2] is not None and vi_tri[t][3] is None), None)
        sau = vi_tri[j][2] if j is not None else None
        if truoc is not None and (sau is None or sau == truoc + (j - k) + 1) and (so is None or so == truoc + 1):
            pages[pi][li] = f"Điều {truoc + 1}. {m.group(3)}"
            truoc += 1
            vi_tri[k] = (pi, li, truoc, None)
            sua += 1
    return sua


def tao_ban_doc(src, dst, la_ban_quet):
    """Bản đọc nhẹ cho sách lật trang: hạ ảnh quét về 150 dpi. Giữ nguyên chữ và bố cục."""
    import pymupdf
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    kich_thuoc = os.path.getsize(src)
    tmp = dst + ".tmp.pdf"
    try:
        with pymupdf.open(src) as doc:
            if la_ban_quet or kich_thuoc / max(1, doc.page_count) > 300_000:
                doc.rewrite_images(dpi_threshold=170, dpi_target=150, quality=65)
            doc.save(tmp, garbage=3, deflate=True)
        if os.path.getsize(tmp) < kich_thuoc * 0.9:
            os.replace(tmp, dst)
            return False
    except Exception as e:
        print(f"    (không nén được bản đọc: {e})")
    if os.path.exists(tmp):
        os.remove(tmp)
    shutil.copyfile(src, dst)
    return True  # bản đọc giống hệt bản gốc


# ----------------------------- Kiểm tra chất lượng -----------------------------
def kiem_tra(entry, units, ti_le, tin_cay, ghi_chu_them):
    van_de, muc = [], 0
    dieu = [u for u in units if u["kind"] == "article"]
    so = [int(re.match(r"\d+", u["articleKey"]).group()) for u in dieu if re.match(r"\d+", u["articleKey"])]
    thieu, trung = [], []
    if so:
        co = set(so)
        thieu = [n for n in range(1, max(so) + 1) if n not in co]
        da = set()
        for u in dieu:
            if u["articleKey"] in da:
                trung.append(u["article"])
            da.add(u["articleKey"])
    if entry["docType"] in LOAI_CO_DIEU and not dieu:
        van_de.append("Không tách được Điều nào")
        muc = 2
    if thieu:
        van_de.append(f"Thiếu Điều {', '.join(map(str, thieu[:8]))}{'…' if len(thieu) > 8 else ''}")
        muc = max(muc, 2 if len(thieu) > max(3, 0.05 * max(so)) else 1)
    if trung:
        van_de.append(f"Trùng {', '.join(trung[:5])}")
        muc = max(muc, 1)
    if ti_le < 0.90:
        van_de.append(f"Chữ lỗi nhiều ({ti_le:.0%} hợp lệ) – có thể phông cũ TCVN3/VNI hoặc bản quét mờ")
        muc = 2
    elif ti_le < 0.97:
        van_de.append(f"Có chữ lỗi ({ti_le:.0%} hợp lệ)")
        muc = max(muc, 1)
    if entry["ocr"]:
        van_de.append("Bản quét – chữ nhận dạng, cần đối chiếu khi trích dẫn")
        muc = max(muc, 1)
        if tin_cay and tin_cay < 70:
            van_de.append(f"Độ tin cậy OCR thấp ({tin_cay:.0f}/100)")
            muc = 2 if tin_cay < 60 else max(muc, 1)
    if not entry["number"]:
        van_de.append("Chưa nhận ra số hiệu")
        muc = max(muc, 1)
    if not entry["docType"]:
        van_de.append("Chưa nhận ra loại văn bản / tên")
        muc = max(muc, 1)
    for g in ghi_chu_them:
        van_de.append(g[1])
        muc = max(muc, g[0])
    return {"muc": muc, "mucGoc": muc, "vanDe": van_de, "thieu": len(thieu), "trung": len(trung),
            "tiLe": round(ti_le, 3), "tinCay": round(tin_cay or 0)}


# ----------------------------- Ghi dữ liệu web -----------------------------
def ghi_dieu(entry, units):
    chuong = []
    out = []
    for u in units:
        c = u["chapter"]
        if c and (not chuong or chuong[-1] != c):
            if c not in chuong:
                chuong.append(c)
        out.append({"k": {"article": "a", "preamble": "m", "page": "t"}[u["kind"]], "a": u["article"], "t": u["title"],
                    "c": chuong.index(c) if c else -1, "p": u["page"], "x": u["text"]})
    ghi_json(os.path.join(THU_MUC_TL, entry["units"]), {"id": entry["id"], "ocr": entry["ocr"], "chuong": chuong, "dieu": out})


def ghi_chi_muc(danh_muc):
    vb = []
    for e in danh_muc["vanBan"]:
        d = doc_json(os.path.join(THU_MUC_TL, e["units"]), None)
        if not d:
            continue
        vb.append({"id": e["id"], "chuong": d["chuong"], "d": [[u["a"], u["t"], u["c"], u["p"]] for u in d["dieu"]]})
    ghi_json(CHI_MUC, {"phienBan": 2, "taoLuc": datetime.datetime.now().isoformat(timespec="seconds"), "vanBan": vb})


def thu_tu(e):
    ma = [m for m, _, _ in CHUYEN_DE]
    return (ma.index(e["category"]) if e["category"] in ma else 99, norm(e["shortTitle"] or e["title"]))


def ghi_danh_muc(danh_muc):
    danh_muc["vanBan"].sort(key=thu_tu)
    danh_muc["chuyenDe"] = [{"id": m, "ten": t} for m, t, _ in CHUYEN_DE]
    ghi_json(DANH_MUC, danh_muc, gon=False)


def nap_danh_muc():
    d = doc_json(DANH_MUC, {})
    if d.get("phienBan") != 2:
        cu = d.get("files", [])
        d = {"phienBan": 2, "_ghi_chu": "Tạo bởi tools/xu-ly-hang-loat.py. Sửa tên/số hiệu/chuyên đề trong bao-cao-kiem-tra.xlsx rồi chạy --ap-dung.",
             "vanBan": [], "_cu": cu}
    d.setdefault("vanBan", [])
    return d


# ----------------------------- Xử lý một văn bản -----------------------------
def xu_ly_mot(src, thu_muc_con, ma, ban_cu, bo_chuyen, args, ghi_de_tt=None, chu_co_san=None):
    duoi = os.path.splitext(src)[1].lower()
    ghi_chu, ocr, tin_cay, nguon = [], False, 0, ""
    sach_rel = f"sach/{ma[3:]}.pdf"
    sach = os.path.join(THU_MUC_TL, sach_rel)
    with tempfile.TemporaryDirectory() as tmp:
        if duoi == ".pdf":
            pdf = src
        else:
            nguon = "word"
            docx_tam = os.path.join(tmp, "vb.docx")
            if duoi == ".docx":
                shutil.copyfile(src, docx_tam)
            else:
                print("    chuyển sang .docx…")
                bo_chuyen.chuyen(src, docx_tam, "docx")
            sach_docx = os.path.join(tmp, "sach.docx")
            try:
                xoa, co_sua = lam_sach_docx(docx_tam, sach_docx)
            except Exception as e:
                xoa, co_sua, sach_docx = 0, False, docx_tam
                ghi_chu.append((1, f"Không lọc được dòng quảng cáo ({e})"))
            if xoa:
                ghi_chu.append((0, f"Đã xóa {xoa} dòng quảng cáo/chú thích trang tải"))
            if co_sua:
                ghi_chu.append((1, "File có theo dõi chỉnh sửa (track changes) – kiểm tra bản đọc"))
            print("    chuyển Word sang PDF…")
            pdf = os.path.join(tmp, "vb.pdf")
            bo_chuyen.chuyen(sach_docx, pdf, "pdf")

        if chu_co_san is not None:
            pages, ocr = chu_co_san
            trang_trong = []
        else:
            pages, trang_trong = trich_chu_pdf(pdf)
        tong_chu = sum(len(l) for p in pages for l in p)
        ti_le, so_tu = ti_le_chu_chuan("\n".join(l for p in pages for l in p))
        can_ocr = []
        if chu_co_san is None and duoi == ".pdf":
            if tong_chu < 40 * len(pages) * 0.25 or (so_tu >= 50 and ti_le < 0.85):
                can_ocr = list(range(len(pages)))
                nguon = "pdf-quet"
                if tong_chu >= 40 * len(pages) * 0.25:
                    ghi_chu.append((1, "Lớp chữ của PDF bị lỗi phông – đã nhận dạng lại bằng OCR"))
            elif trang_trong:
                can_ocr = trang_trong
                nguon = "pdf-hon-hop"
                ghi_chu.append((1, f"{len(trang_trong)} trang là ảnh quét – đã OCR riêng các trang này"))
            else:
                nguon = "pdf-chu"
        elif chu_co_san is not None:
            nguon = "pdf-quet" if ocr else "pdf-chu"
        if duoi != ".pdf" and so_tu >= 50 and ti_le < 0.85:
            ghi_chu.append((2, "File Word dùng phông cũ (TCVN3/VNI) – cần chuyển mã sang Unicode bằng Unikey rồi xử lý lại"))
        if can_ocr:
            if args.khong_ocr:
                ghi_chu.append((2, "Bản quét chưa OCR (đã chạy với --khong-ocr)"))
            else:
                print(f"    nhận dạng chữ {len(can_ocr)} trang…")
                kq = ocr_cac_trang(pdf, can_ocr, dpi=args.dpi)
                for i, (lines, _) in kq.items():
                    pages[i] = lines
                tin = [t for _, t in kq.values() if t]
                tin_cay = sum(tin) / len(tin) if tin else 0
                ocr = True
                ti_le, so_tu = ti_le_chu_chuan("\n".join(l for p in pages for l in p))
        if ocr:
            n_sua = sua_tieu_de_dieu(pages)
            if n_sua:
                ghi_chu.append((0, f"Đã tự sửa {n_sua} tiêu đề Điều bị OCR đọc sai (theo số thứ tự liền kề)"))

        tt = doc_thong_tin(pages)
        if ghi_de_tt and ghi_de_tt.get("readerFile") and os.path.exists(os.path.join(THU_MUC_TL, ghi_de_tt["readerFile"])):
            os.makedirs(os.path.dirname(sach), exist_ok=True)
            shutil.copyfile(os.path.join(THU_MUC_TL, ghi_de_tt["readerFile"]), sach)
            giong_goc = False
        else:
            giong_goc = tao_ban_doc(pdf, sach, nguon in ("pdf-quet", "pdf-hon-hop"))

    # Bản để tải về: Word -> bản đọc PDF; PDF -> bản gốc nếu không quá lớn
    tai_ve, ghi_chu_goc = sach_rel, ""
    if duoi == ".pdf" and not giong_goc:
        if os.path.getsize(src) <= args.goc_toi_da * 1024 * 1024:
            goc_rel = f"goc/{ma[3:]}.pdf"
            os.makedirs(os.path.join(THU_MUC_TL, "goc"), exist_ok=True)
            shutil.copyfile(src, os.path.join(THU_MUC_TL, goc_rel))
            tai_ve = goc_rel
        else:
            ghi_chu_goc = f"Bản gốc {kb(os.path.getsize(src))} – quá lớn, nút tải về dùng bản đọc. Có thể dán link Drive vào cột 'Link tải bản gốc'."
            ghi_chu.append((0, ghi_chu_goc))

    cu = ban_cu or {}
    da_sua = set(cu.get("daSua", [])) if not args.lam_moi_thong_tin else set()
    da_sua |= {k for k in ("title", "shortTitle", "number", "category", "year") if (ghi_de_tt or {}).get(k)}
    giu = lambda k, v: cu[k] if (k in da_sua and cu.get(k)) else v  # noqa: E731  giữ phần người dùng đã sửa tay
    ghi_de_tt = ghi_de_tt or {}
    tieu_de = ghi_de_tt.get("title") or tt["title"] or os.path.splitext(os.path.basename(src))[0].replace("_", " ")
    cd, cd_chac = doan_chuyen_de(tieu_de, thu_muc_con)
    entry = {
        "id": ma,
        "title": giu("title", tieu_de),
        "shortTitle": giu("shortTitle", ghi_de_tt.get("shortTitle") or ten_ngan({**tt, "title": tieu_de})),
        "docType": tt["docType"],
        "number": giu("number", ghi_de_tt.get("number") or tt["number"]),
        "year": giu("year", ghi_de_tt.get("year") or tt["year"]),
        "date": tt["date"],
        "category": giu("category", ghi_de_tt.get("category") or cd),
        "source": nguon,
        "ocr": ocr,
        "reader": sach_rel,
        "download": tai_ve,
        "downloadUrl": cu.get("downloadUrl", ""),
        "pages": len(pages),
        "articles": 0,
        "units": f"dieu/{ma[3:]}.json",
        "readerSize": os.path.getsize(sach),
        "sha": sha16(src),
        "daSua": sorted(da_sua),
        "sourceFile": (os.path.relpath(src, args.thu_muc_nguon)
                       if args.thu_muc_nguon and os.path.abspath(src).startswith(args.thu_muc_nguon + os.sep) else os.path.basename(src)),
    }
    if not cd_chac and not ghi_de_tt.get("category") and not cu.get("category"):
        ghi_chu.append((0, f"Chuyên đề do máy đoán: {TEN_CD[cd]}"))
    units = tach_dieu(ma, bo_dau_chan_trang(pages))
    entry["articles"] = sum(1 for u in units if u["kind"] == "article")
    ghi_dieu(entry, units)
    if entry["readerSize"] / max(1, entry["pages"]) > 250 * 1024:  # sách tải theo từng trang, nên xét theo trang
        ghi_chu.append((1, f"Bản đọc nặng {kb(entry['readerSize'] // max(1, entry['pages']))}/trang – lật trang trên điện thoại sẽ chậm"))
    cl = kiem_tra(entry, units, ti_le, tin_cay, ghi_chu)
    return entry, cl


# ----------------------------- Báo cáo Excel -----------------------------
COT = ["Mức", "Vấn đề cần xem", "File nguồn", "Tên văn bản", "Tên ngắn trên bìa", "Số hiệu", "Năm", "Chuyên đề",
       "Loại file", "Số trang", "Số Điều", "Chữ hợp lệ", "Bản đọc", "Link tải bản gốc", "Xóa khỏi web (x)", "Mã"]
COT_SUA = {"Tên văn bản", "Tên ngắn trên bìa", "Số hiệu", "Năm", "Chuyên đề", "Link tải bản gốc", "Xóa khỏi web (x)"}
TEN_NGUON = {"word": "Word", "pdf-chu": "PDF có chữ", "pdf-quet": "PDF bản quét", "pdf-hon-hop": "PDF có trang quét"}


def xuat_excel(danh_muc, chat_luong):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation
    wb = Workbook()
    ws = wb.active
    ws.title = "Kiểm tra"
    ws.append(COT)
    mau = {2: ("ĐỎ – cần xem", "F8CBAD"), 1: ("VÀNG – nên xem", "FFE699"), 0: ("XANH – đạt", "C6EFCE")}
    hang = sorted(danh_muc["vanBan"], key=lambda e: (-chat_luong.get(e["id"], {}).get("muc", 0), thu_tu(e)))
    for e in hang:
        cl = chat_luong.get(e["id"], {"muc": 0, "vanDe": [], "tiLe": 0})
        ws.append([mau[cl["muc"]][0], "; ".join(cl["vanDe"]), e.get("sourceFile", ""), e["title"], e["shortTitle"],
                   e["number"], e["year"], TEN_CD.get(e["category"], e["category"]), TEN_NGUON.get(e["source"], e["source"]),
                   e["pages"], e["articles"], f"{cl.get('tiLe', 0):.0%}", kb(e["readerSize"]), e.get("downloadUrl", ""), "", e["id"]])
        ws.cell(ws.max_row, 1).fill = PatternFill("solid", fgColor=mau[cl["muc"]][1])
    rong = [16, 60, 34, 50, 32, 20, 7, 24, 14, 9, 9, 10, 10, 30, 12, 34]
    for i, w in enumerate(rong):
        ws.column_dimensions[chr(65 + i)].width = w
    for i, ten in enumerate(COT, 1):
        c = ws.cell(1, i)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78" if ten in COT_SUA else "595959")
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for row in ws.iter_rows(min_row=2):
        row[1].alignment = Alignment(wrap_text=True, vertical="top")
        row[3].alignment = Alignment(wrap_text=True, vertical="top")
    dv = DataValidation(type="list", formula1='"' + ",".join(t for _, t, _ in CHUYEN_DE) + '"', allow_blank=False)
    ws.add_data_validation(dv)
    dv.add(f"H2:H{max(2, ws.max_row)}")
    ws.freeze_panes = "D2"
    ws.auto_filter.ref = ws.dimensions
    hd = wb.create_sheet("Hướng dẫn")
    for dong in [
        "Cột tiêu đề XANH DƯƠNG là cột được sửa: Tên văn bản, Tên ngắn trên bìa, Số hiệu, Năm, Chuyên đề, Link tải bản gốc, Xóa khỏi web.",
        "Sửa xong, lưu file, đóng Excel, rồi chạy: ap-dung-bao-cao.bat (hoặc python tools/xu-ly-hang-loat.py --ap-dung).",
        "ĐỎ: phải xem – văn bản có thể tách Điều sai, thiếu Điều, chữ lỗi phông. Mở sách trên web đối chiếu.",
        "VÀNG: nên xem – bản quét (chữ nhận dạng), thiếu số hiệu, chuyên đề do máy đoán…",
        "Văn bản lỗi phông cũ (TCVN3/VNI): mở bằng Word, dùng Unikey chuyển mã sang Unicode, lưu lại rồi chạy xử lý lại.",
        "Đánh dấu x ở cột 'Xóa khỏi web' để gỡ văn bản (xóa bản đọc, toàn văn khỏi thư mục web).",
        "File này KHÔNG được đưa lên web.",
    ]:
        hd.append([dong])
    hd.column_dimensions["A"].width = 130
    try:
        wb.save(BAO_CAO)
        return BAO_CAO
    except PermissionError:
        khac = BAO_CAO.replace(".xlsx", f"-{datetime.datetime.now():%H%M%S}.xlsx")
        wb.save(khac)
        return khac


def danh_dau_trung_so(dm, chat_luong):
    """Đánh dấu ĐỎ các văn bản trùng số hiệu (thường là cùng một văn bản đưa lên hai lần)."""
    theo_so = {}
    for e in dm["vanBan"]:
        if e["number"]:
            theo_so.setdefault(norm(e["number"]).replace(" ", ""), []).append(e)
    for e in dm["vanBan"]:
        cl = chat_luong.setdefault(e["id"], {"muc": 0, "mucGoc": 0, "vanDe": []})
        cl["vanDe"] = [v for v in cl["vanDe"] if not v.startswith("Trùng số hiệu")]
        cl["muc"] = cl.get("mucGoc", cl["muc"])
        cung = [x for x in theo_so.get(norm(e["number"]).replace(" ", ""), []) if x is not e] if e["number"] else []
        if cung:
            cl["vanDe"].append(f"Trùng số hiệu {e['number']} với: {', '.join(x.get('sourceFile') or x['id'] for x in cung)}")
            cl["muc"] = 2


def ap_dung_excel(duong_dan):
    from openpyxl import load_workbook
    ws = load_workbook(duong_dan)["Kiểm tra"]
    tieu_de = [c.value for c in ws[1]]
    vt = {t: i for i, t in enumerate(tieu_de)}
    dm = nap_danh_muc()
    theo_ma = {e["id"]: e for e in dm["vanBan"]}
    sua = xoa = 0
    bo_qua = doc_json(BO_QUA, {})
    for row in ws.iter_rows(min_row=2, values_only=True):
        ma = row[vt["Mã"]]
        e = theo_ma.get(ma)
        if not e:
            continue
        if str(row[vt["Xóa khỏi web (x)"]] or "").strip():
            for k in ("reader", "units"):
                p = os.path.join(THU_MUC_TL, e[k])
                if os.path.exists(p):
                    os.remove(p)
            if e["download"].startswith("goc/") and os.path.exists(os.path.join(THU_MUC_TL, e["download"])):
                os.remove(os.path.join(THU_MUC_TL, e["download"]))
            dm["vanBan"].remove(e)
            bo_qua[e.get("sourceFile") or e["id"]] = e["sha"]
            xoa += 1
            continue
        moi = {
            "title": str(row[vt["Tên văn bản"]] or "").strip() or e["title"],
            "shortTitle": str(row[vt["Tên ngắn trên bìa"]] or "").strip() or e["shortTitle"],
            "number": str(row[vt["Số hiệu"]] or "").strip(),
            "year": str(row[vt["Năm"]] or "").strip(),
            "category": MA_CD_THEO_TEN.get(str(row[vt["Chuyên đề"]] or "").strip(), e["category"]),
            "downloadUrl": str(row[vt["Link tải bản gốc"]] or "").strip(),
        }
        doi = [k for k, v in moi.items() if e.get(k, "") != v]
        if doi:
            e.update(moi)
            e["daSua"] = sorted(set(e.get("daSua", [])) | set(doi))
            sua += 1
    ghi_json(BO_QUA, bo_qua)
    ghi_danh_muc(dm)
    ghi_chi_muc(dm)
    chat_luong = doc_json(CHAT_LUONG, {})
    for e in dm["vanBan"]:
        cl = chat_luong.get(e["id"])
        if cl:  # người dùng đã xem và sửa: bỏ các nhắc nhở về thông tin
            cl["vanDe"] = [v for v in cl["vanDe"] if not v.startswith(("Chưa nhận ra số hiệu", "Chuyên đề do máy đoán"))]
    danh_dau_trung_so(dm, chat_luong)
    ghi_json(CHAT_LUONG, chat_luong)
    bc = xuat_excel(dm, chat_luong)
    print(f"Đã áp dụng: sửa {sua} văn bản, xóa {xoa} văn bản. Danh mục còn {len(dm['vanBan'])} văn bản.")
    print(f"Báo cáo đã cập nhật: {bc}")


# ----------------------------- Chương trình chính -----------------------------
def danh_sach_nguon(thu_muc):
    ra = []
    for goc, dirs, files in os.walk(thu_muc):
        dirs[:] = [d for d in dirs if not d.startswith((".", "_"))]
        for f in sorted(files):
            if os.path.splitext(f)[1].lower() in DUOI_NHAN and not f.startswith(("~$", ".")):
                p = os.path.join(goc, f)
                ra.append((p, os.path.relpath(goc, thu_muc).split(os.sep) if goc != thu_muc else []))
    return ra


def main():
    ap = argparse.ArgumentParser(description="Xử lý hàng loạt văn bản pháp luật cho website")
    ap.add_argument("thu_muc_nguon", nargs="?", help="thư mục chứa file Word/PDF cần đưa lên")
    ap.add_argument("--ap-dung", nargs="?", const=BAO_CAO, metavar="FILE_EXCEL", help="áp dụng phần sửa trong báo cáo Excel")
    ap.add_argument("--nap-van-ban-cu", action="store_true", help="chuyển các PDF đang có ở tai-lieu-phap-ly/ sang cách lưu mới")
    ap.add_argument("--lam-lai", action="store_true", help="xử lý lại cả file đã xử lý (mặc định bỏ qua file không đổi)")
    ap.add_argument("--lam-moi-thong-tin", action="store_true", help="ghi đè tên/số hiệu/chuyên đề đã sửa tay bằng kết quả máy đọc")
    ap.add_argument("--khong-ocr", action="store_true", help="bỏ qua nhận dạng chữ cho bản quét (chạy nhanh để xem trước)")
    ap.add_argument("--dpi", type=int, default=300, help="độ phân giải khi OCR (mặc định 300)")
    ap.add_argument("--goc-toi-da", type=float, default=10, help="đưa bản gốc PDF lên web nếu không quá số MB này (mặc định 10)")
    args = ap.parse_args()

    if args.ap_dung:
        return ap_dung_excel(args.ap_dung)
    if not args.thu_muc_nguon and not args.nap_van_ban_cu:
        ap.print_help()
        return 1
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        print("Thiếu gói pymupdf. Chạy: pip install pymupdf python-docx openpyxl pywin32")
        return 1

    dm = nap_danh_muc()
    chat_luong = doc_json(CHAT_LUONG, {})
    theo_ma = {e["id"]: e for e in dm["vanBan"]}
    viec = []  # (đường dẫn, thư mục con, mã, ghi đè thông tin, chữ có sẵn)

    if args.nap_van_ban_cu:
        cu = {f["file"]: f for f in dm.get("_cu", [])} or {f["file"]: f for f in doc_json(DANH_MUC, {}).get("files", [])}
        for f in sorted(os.listdir(THU_MUC_TL)):
            if not f.lower().endswith(".pdf"):
                continue
            meta = cu.get(f, {})
            chu = None
            # chỉ dùng lại chữ OCR đã có (tốn thời gian); PDF có chữ được đọc lại để OCR thêm các trang ảnh
            phu = meta.get("ocr") or "ocr/" + f[:-4] + ".json"
            if os.path.exists(os.path.join(THU_MUC_TL, phu)):
                d = doc_json(os.path.join(THU_MUC_TL, phu), {})
                chu = ([[nfc_line(l) for l in p if nfc_line(l)] for p in d.get("pages", [])], True)
            ma = "tl-" + slug(f[:-4])
            viec.append((os.path.join(THU_MUC_TL, f), [], ma, meta, chu))

    if args.thu_muc_nguon:
        args.thu_muc_nguon = os.path.abspath(args.thu_muc_nguon)
        if not os.path.isdir(args.thu_muc_nguon):
            print("Không thấy thư mục:", args.thu_muc_nguon)
            return 1
        da_dung = {v[2] for v in viec} | set(theo_ma)
        nguon_cu = {e.get("sourceFile"): e["id"] for e in dm["vanBan"]}
        bo_qua = doc_json(BO_QUA, {})
        for p, con in danh_sach_nguon(args.thu_muc_nguon):
            rel = os.path.relpath(p, args.thu_muc_nguon)
            if rel in bo_qua and bo_qua[rel] == sha16(p):
                print(f"Bỏ qua (đã gỡ khỏi web): {rel}")
                continue
            ma = nguon_cu.get(rel)
            if not ma:
                goc_ma = "tl-" + (slug(os.path.splitext(os.path.basename(p))[0]) or "van-ban")
                ma, k = goc_ma, 2
                while ma in da_dung:
                    ma, k = f"{goc_ma}-{k}", k + 1
            da_dung.add(ma)
            viec.append((p, con, ma, None, None))
    else:
        args.thu_muc_nguon = None

    bo_chuyen = BoChuyenWord()
    loi = []
    bat_dau = datetime.datetime.now()
    try:
        for n, (p, con, ma, ghi_de, chu) in enumerate(viec, 1):
            cu = theo_ma.get(ma)
            ten = os.path.basename(p)
            if cu and not args.lam_lai and cu.get("sha") == sha16(p) and os.path.exists(os.path.join(THU_MUC_TL, cu["reader"])):
                print(f"[{n}/{len(viec)}] {ten}: không đổi, bỏ qua")
                continue
            print(f"[{n}/{len(viec)}] {ten}")
            try:
                entry, cl = xu_ly_mot(p, con, ma, cu, bo_chuyen, args, ghi_de, chu)
            except Exception as e:
                print(f"    LỖI: {e}")
                loi.append((ten, str(e)))
                continue
            if cu:
                dm["vanBan"].remove(cu)
            dm["vanBan"].append(entry)
            theo_ma[ma] = entry
            chat_luong[ma] = cl
            print(f"    {TEN_NGUON.get(entry['source'], entry['source'])} · {entry['pages']} trang · {entry['articles']} Điều · "
                  f"{entry['shortTitle']} · {['XANH', 'VÀNG', 'ĐỎ'][cl['muc']]}")
            ghi_danh_muc(dm)            # ghi sau mỗi văn bản: dừng giữa chừng vẫn giữ được phần đã làm
            ghi_json(CHAT_LUONG, chat_luong)
    finally:
        bo_chuyen.dong()

    if args.nap_van_ban_cu:
        dm.pop("_cu", None)
    ghi_danh_muc(dm)
    ghi_chi_muc(dm)
    danh_dau_trung_so(dm, chat_luong)
    ghi_json(CHAT_LUONG, chat_luong)
    bc = xuat_excel(dm, chat_luong)

    tong_web = 0
    for goc, _, files in os.walk(THU_MUC_TL):
        tong_web += sum(os.path.getsize(os.path.join(goc, f)) for f in files)
    dem = [sum(1 for e in dm["vanBan"] if chat_luong.get(e["id"], {}).get("muc") == m) for m in (2, 1, 0)]
    print("\n================ KẾT QUẢ ================")
    print(f"Danh mục: {len(dm['vanBan'])} văn bản · {sum(e['articles'] for e in dm['vanBan'])} Điều · "
          f"chỉ mục tìm kiếm {kb(os.path.getsize(CHI_MUC))}")
    print(f"ĐỎ (phải xem): {dem[0]} · VÀNG (nên xem): {dem[1]} · XANH: {dem[2]}")
    print(f"Thư mục tai-lieu-phap-ly trên web: {kb(tong_web)}" + ("  << GẦN GIỚI HẠN 1 GB CỦA GITHUB PAGES" if tong_web > 800 * 1024 * 1024 else ""))
    if loi:
        print(f"Lỗi {len(loi)} file:")
        for t, e in loi:
            print(f"  - {t}: {e}")
    print(f"Báo cáo kiểm tra: {bc}")
    print(f"Thời gian: {str(datetime.datetime.now() - bat_dau).split('.')[0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
