"""
أدوات PDF: الختم، كتابة ملف المراسلة، إضافة الصفحات، الملف التجريبي.
"""

import io
import os
import tempfile

from deps import FITZ_OK, Image, ImageDraw, ImageFont, fitz
from config import APP_NAME


def make_placeholder_pdf(path, pages=1, label="Sample"):
    """ملف PDF تجريبي بسيط (يُستبدل بالمسح الحقيقي في المرحلة 2)."""
    n = max(1, pages)
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(n))
    objs = ["<< /Type /Catalog /Pages 2 0 R >>",
            f"<< /Type /Pages /Kids [{kids}] /Count {n} >>",
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for i in range(n):
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                    f"/Contents {5 + 2 * i} 0 R /Resources << /Font << /F1 3 0 R >> >> >>")
        stream = f"BT /F1 24 Tf 60 780 Td ({label} - page {i + 1}) Tj ET"
        objs.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for o in offs:
        out += f"{o:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref}\n%%EOF").encode()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(out)


def _load_font(size):
    candidates = [
        r"C:\Windows\Fonts\tahoma.ttf",
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "arial.ttf", "DejaVuSans.ttf", "Arial.ttf",
    ]
    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def stamp_first_page(img, seq, year, recv_date):
    """ختم صغير في شريط أبيض أسفل الصفحة الأولى (لا يغطي نص الوثيقة)."""
    w, h = img.size
    strip = max(26, int(h * 0.035))
    canvas = Image.new("L" if img.mode == "L" else "RGB", (w, h + strip), "white")
    canvas.paste(img, (0, 0))
    d = ImageDraw.Draw(canvas)
    size = max(11, int(strip * 0.55))
    font = _load_font(size)
    text = f"No. {seq}/{year}   |   {recv_date}   |   {APP_NAME}"
    tw = d.textlength(text, font=font)
    d.text(((w - tw) / 2, h + (strip - size) / 2 - 1), text, fill=0, font=font)
    return canvas


def _prepared_page_image(src, rot):
    with Image.open(src) as opened:
        im = opened.copy()
    if rot:
        im = im.rotate(-rot, expand=True)
    if im.mode not in ("L", "RGB"):
        im = im.convert("RGB")
    return im


def _add_image_page(doc, im, dpi):
    """إضافة صورة إلى PDF بأبعادها الفعلية حسب دقتها، دون إعادة تحجيم البكسلات."""
    width_pt = im.width / float(dpi) * 72
    height_pt = im.height / float(dpi) * 72
    page = doc.new_page(width=width_pt, height=height_pt)
    buffer = io.BytesIO()
    im.save(buffer, "PNG", compress_level=1)
    page.insert_image(page.rect, stream=buffer.getvalue())


def make_pdf_writer(spec, recv_date):
    """spec = [(مسار الصورة، تدوير بالدرجات مع عقارب الساعة، دقة)] بترتيب الصفحات."""
    def writer(path, seq, year):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if FITZ_OK:
            doc = fitz.open()
            try:
                for i, (src, rot, dpi) in enumerate(spec):
                    im = _prepared_page_image(src, rot)
                    if i == 0:
                        im = stamp_first_page(im, seq, year, recv_date)
                    _add_image_page(doc, im, dpi)
                    im.close()
                doc.save(path, garbage=4, deflate=True)
            finally:
                doc.close()
            return
        pages = []
        for i, (src, rot, dpi) in enumerate(spec):
            im = _prepared_page_image(src, rot)
            if i == 0:
                im = stamp_first_page(im, seq, year, recv_date)
            pages.append(im)
        pages[0].save(path, "PDF", resolution=float(spec[0][2]), save_all=True,
                      append_images=pages[1:])
    return writer


def append_pages_to_pdf(path, spec):
    """إضافة صفحات ممسوحة إلى نهاية PDF موجود دون ختمها."""
    if not FITZ_OK:
        raise RuntimeError("مكتبة PyMuPDF غير مثبتة، وهي مطلوبة لإضافة صفحات إلى PDF موجود.")
    doc = fitz.open(path)
    tmp = None
    try:
        for src, rot, dpi in spec:
            im = _prepared_page_image(src, rot)
            _add_image_page(doc, im, dpi)
            im.close()
        fd, tmp = tempfile.mkstemp(suffix=".pdf", dir=os.path.dirname(path))
        os.close(fd)
        os.remove(tmp)
        doc.save(tmp, garbage=4, deflate=True)
    finally:
        doc.close()
    os.replace(tmp, path)


def truncate_pdf(path, page_count):
    """حذف الصفحات الزائدة عن العدد المطلوب (للتراجع عن إضافة صفحات)."""
    if not FITZ_OK:
        raise RuntimeError("مكتبة PyMuPDF غير مثبتة.")
    doc = fitz.open(path)
    tmp = None
    try:
        if doc.page_count > page_count:
            doc.delete_pages(page_count, doc.page_count - 1)
        fd, tmp = tempfile.mkstemp(suffix=".pdf", dir=os.path.dirname(path))
        os.close(fd)
        os.remove(tmp)
        doc.save(tmp, garbage=4, deflate=True)
    finally:
        doc.close()
    os.replace(tmp, path)
