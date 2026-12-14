/**
 * Tạo sẵn tệp chữ cho PDF có lớp chữ, để website không phải tải cả file PDF chỉ để tách Điều.
 *
 * Cách dùng (cần Node.js 18+):
 *   npm install pdfjs-dist@3.11.174 --no-save
 *   node tools/tao-tep-trich-xuat.js "tai-lieu-phap-ly/Ten-van-ban.pdf"
 *
 * Kết quả: tai-lieu-phap-ly/chu/Ten-van-ban.json
 * Thêm "textLayer": "chu/Ten-van-ban.json" cho văn bản đó trong danh-muc.json.
 * Cách ghép dòng giống hệt js/legal-library.js (extractPageLines), nên kết quả tra cứu không đổi.
 */
const fs = require('fs');
const path = require('path');
const pdfjsLib = require('pdfjs-dist/legacy/build/pdf.js');

async function extractPageLines(page) {
  const tc = await page.getTextContent();
  const lines = [];
  let cur = '';
  let lastY = null;
  let lastX = null;
  for (const it of tc.items) {
    if (typeof it.str !== 'string') continue;
    const y = it.transform[5];
    const x = it.transform[4];
    const h = Math.abs(it.height || it.transform[3] || 10);
    if (lastY !== null && Math.abs(y - lastY) > Math.max(2, h * 0.5)) {
      lines.push(cur);
      cur = '';
      lastX = null;
    }
    if (cur && lastX !== null && it.str && !/\s$/.test(cur) && !/^\s/.test(it.str) && x - lastX > h * 0.2) {
      cur += ' ';
    }
    cur += it.str;
    lastX = x + (it.width || 0);
    lastY = y;
    if (it.hasEOL) {
      lines.push(cur);
      cur = '';
      lastY = null;
      lastX = null;
    }
  }
  if (cur) lines.push(cur);
  return lines.map(l => l.normalize('NFC').replace(/\s+/g, ' ').trim()).filter(Boolean);
}

(async () => {
  const file = process.argv[2];
  if (!file) { console.error('Thiếu đường dẫn file PDF'); process.exit(1); }
  const data = new Uint8Array(fs.readFileSync(file));
  const pdf = await pdfjsLib.getDocument({ data, useSystemFonts: false }).promise;
  const pages = [];
  for (let p = 1; p <= pdf.numPages; p++) {
    const page = await pdf.getPage(p);
    pages.push(await extractPageLines(page));
    page.cleanup();
  }
  const outDir = path.join(path.dirname(file), 'chu');
  fs.mkdirSync(outDir, { recursive: true });
  const out = path.join(outDir, path.basename(file).replace(/\.pdf$/i, '.json'));
  fs.writeFileSync(out, JSON.stringify({
    _ghi_chu: 'Chữ trích từ lớp chữ của PDF gốc (không qua nhận dạng). Tạo bằng tools/tao-tep-trich-xuat.js.',
    engine: 'pdfjs-3.11.174',
    file: path.basename(file),
    numPages: pdf.numPages,
    pages
  }));
  const chars = pages.reduce((a, l) => a + l.join('').length, 0);
  console.log(`Đã ghi ${out}: ${pdf.numPages} trang, ${chars} ký tự`);
})();
