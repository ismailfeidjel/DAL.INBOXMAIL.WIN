"""
OCR تجريبي: استخراج نص المراسلة بـ Tesseract وحقول مقترحة منه.
يعمل محليًا دون إنترنت؛ إن غاب Tesseract يرجع خطأ واضحًا ولا يعطّل البرنامج.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile

from deps import FITZ_OK, fitz

MONTHS = {
    "جانفي": 1, "يناير": 1, "فيفري": 2, "فبراير": 2, "مارس": 3,
    "أفريل": 4, "أبريل": 4, "ماي": 5, "مايو": 5, "جوان": 6, "يونيو": 6,
    "جويلية": 7, "يوليو": 7, "أوت": 8, "أغسطس": 8, "سبتمبر": 9,
    "أكتوبر": 10, "نوفمبر": 11, "ديسمبر": 12,
}


def tesseract_path():
    # Bundled copy inside the EXE (PyInstaller _internal/tesseract) first.
    bases = [getattr(sys, "_MEIPASS", ""),
             os.path.dirname(os.path.abspath(sys.executable)),
             os.path.dirname(os.path.abspath(__file__))]
    for base in bases:
        if base:
            cand = os.path.join(base, "tesseract", "tesseract.exe")
            if os.path.exists(cand):
                return cand
    found = shutil.which("tesseract")
    if found:
        return found
    for cand in (r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                 r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"):
        if os.path.exists(cand):
            return cand
    return None


def ocr_available():
    return tesseract_path() is not None


def _ocr_image(path):
    exe = tesseract_path()
    if not exe:
        raise RuntimeError(
            "Tesseract غير مثبت. ثبّته مع اللغتين العربية والفرنسية ثم أعد المحاولة.")
    out = subprocess.run(
        [exe, path, "stdout", "-l", "ara+fra", "--psm", "6"],
        capture_output=True, timeout=180)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.decode("utf-8", "replace").strip()
                           or "فشل OCR")
    return out.stdout.decode("utf-8", "replace").strip()


def ocr_file(path, rotation=0):
    """نص ملف PDF (كل الصفحات) أو صورة واحدة."""
    if not path.lower().endswith(".pdf"):
        return _ocr_image(path)
    if not FITZ_OK:
        raise RuntimeError("PyMuPDF غير مثبت، لا يمكن قراءة صفحات PDF.")
    texts = []
    with fitz.open(path) as doc:
        for page in doc:
            pix = page.get_pixmap(dpi=300)
            fd, tmp = tempfile.mkstemp(suffix=".png")
            os.close(fd)
            try:
                pix.save(tmp)
                texts.append(_ocr_image(tmp))
            finally:
                os.remove(tmp)
    return "\n".join(t for t in texts if t)


def _clean(text):
    return re.sub(r"\s+", " ", text or "").strip(" .،؛:|-")


def extract_fields(text):
    """حقول مقترحة من نص OCR: الموضوع، المرسل، الرقم، التاريخ، الأهمية."""
    lines = [_clean(ln) for ln in (text or "").splitlines()]
    lines = [ln for ln in lines if ln]
    fields = {}

    for i, ln in enumerate(lines):
        m = re.search(r"(?:الموضوع|ف\s*/\s*ي)\s*[:：]?\s*(.+)", ln)
        if m:
            subject = m.group(1)
            # الموضوع قد يمتد لسطر ثانٍ قبل أول فقرة تبدأ بفعل مخاطبة.
            if i + 1 < len(lines) and not re.match(
                    r"(يشرفني|أتشرف|أطلب|المرسل|إلى|تحية)", lines[i + 1]):
                subject += " " + lines[i + 1]
            fields["subject"] = _clean(re.sub(r"^ف\s*/\s*ي\s*", "", subject))
            break

    for ln in lines:
        m = re.search(r"المرسل\s*[:：]\s*(.+)", ln)
        if m:
            fields["sender"] = _clean(m.group(1))
            break

    m = re.search(r"(?:رقم|N[°o]?|№)\s*[:.]?\s*(\d{2,6})\b", text or "")
    if m:
        fields["ref_no"] = m.group(1)

    for name, month in MONTHS.items():
        m = re.search(r"(\d{1,2})\s*" + name + r"\s*(\d{4})", text or "")
        if m:
            fields["ref_date"] = (f"{int(m.group(2)):04d}-{month:02d}-"
                                  f"{int(m.group(1)):02d}")
            break

    if "مستعجل جدا" in (text or "") or "مستعجل جدًا" in (text or ""):
        fields["importance"] = "مستعجل"
    m = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text or "")
    if m:
        fields["email"] = m.group(0)
    return fields
