"""
المجلد الرئيسي ومسارات الملفات وأسماء المجلدات.
ROOT / DB_PATH / BACKUP_DIR تتغير عند التشغيل، فاقرأها دائمًا بالشكل paths.ROOT
ولا تنسخها بـ from paths import ROOT (وإلا تبقى قيمتها القديمة).
"""

import json
import os
import re
import subprocess
import sys

from PyQt5.QtWidgets import QFileDialog, QMessageBox

from config import D_ROOT, LOCAL_ROOT, SCRIPT_DIR, USE_D_DRIVE


ROOT = DB_PATH = BACKUP_DIR = ""        # تُحدَّد عند التشغيل (setup_paths)
BACKUP_WARNING = ""                     # تحذير النسخ الاحتياطي إن تعذر إنشاؤه


def choose_root():
    """يحدد المجلد الرئيسي. إن لم يوجد القرص D يسأل المستخدم."""
    if not USE_D_DRIVE:
        return LOCAL_ROOT
    if os.path.isdir("D:\\"):
        return D_ROOT
    cfg = os.path.join(SCRIPT_DIR, "config.json")
    try:
        with open(cfg, encoding="utf-8") as f:
            r = json.load(f).get("root", "")
        if r and os.path.isdir(os.path.dirname(r)):
            return r
    except Exception:
        pass
    QMessageBox.warning(None, "القرص D غير موجود",
                        "لم يتم العثور على القرص D.\nاختر مجلدًا بديلًا للبريد الوارد.")
    d = QFileDialog.getExistingDirectory(None, "اختر المجلد الرئيسي")
    if not d:
        sys.exit(0)
    r = os.path.join(d, "البريد الوارد")
    with open(cfg, "w", encoding="utf-8") as f:
        json.dump({"root": r}, f, ensure_ascii=False)
    return r


def setup_paths(root):
    global ROOT, DB_PATH, BACKUP_DIR
    ROOT = root
    DB_PATH = os.path.join(ROOT, "data.db")
    # في وضع التجربة المحلي تكون النسخ بجانب البيانات، وفي الوضع الحقيقي مسارها ثابت على D.
    BACKUP_DIR = (r"D:\البريد الوارد\النسخ الاحتياطي" if USE_D_DRIVE
                  else os.path.join(ROOT, "النسخ الاحتياطي"))
    os.makedirs(ROOT, exist_ok=True)


def safe_name(s, limit=100):
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", s or "")
    s = re.sub(r"\s+", " ", s).strip(" .")
    s = s[:limit].strip(" .") or "بدون_اسم"
    if s.split(".")[0].upper() in {
            "CON", "PRN", "AUX", "NUL",
            *(f"COM{i}" for i in range(1, 10)),
            *(f"LPT{i}" for i in range(1, 10))}:
        s = f"{s[:max(1, limit - 1)]}_"
    return s


def full_path(rel):
    return os.path.join(ROOT, *re.split(r"[\\/]+", rel or ""))


def rel_path_for(folder_name, year, seq, subject):
    prefix = f"{seq}-{year}-"
    subject_limit = max(1, 100 - len(prefix) - len(".pdf"))
    filename = f"{prefix}{safe_name(subject, subject_limit)}.pdf"
    return "\\".join((safe_name(folder_name), str(year), filename))


def unique_rel(rel):
    """إن وُجد ملف بالاسم نفسه يُضاف _2 ولا يُستبدل القديم أبدًا."""
    folder, filename = os.path.split(rel.replace("/", "\\"))
    stem, ext = os.path.splitext(filename)
    cand, n = rel, 2
    while os.path.exists(full_path(cand)):
        suffix = f"_{n}"
        new_name = f"{stem[:max(1, 100 - len(ext) - len(suffix))]}{suffix}{ext}"
        cand = "\\".join((folder, new_name)) if folder else new_name
        n += 1
    return cand


def open_path(p):
    if sys.platform.startswith("win"):
        os.startfile(p)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", p])
    else:
        subprocess.Popen(["xdg-open", p])
