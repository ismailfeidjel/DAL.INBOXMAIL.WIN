"""
صفحات الإدارة: الجهات، المصالح، الإحصائيات، الإعدادات.
"""

import os
import sqlite3
from datetime import date

from PyQt5.QtCore import QSize, Qt, pyqtSignal
from PyQt5.QtGui import QBrush, QColor
from PyQt5.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
    QMessageBox, QProgressBar, QPushButton, QVBoxLayout, QWidget
)

import paths
from config import MONTHS_AR, REPLY
from database import db, get_setting
from importer import import_senders, read_sender_import_file
from paths import safe_name
from repository import add_dept, add_sender, rename_sender_folder
from ui.dialogs import DeptDialog, SenderDialog
from ui.icons import make_nav_icon
from ui.widgets import item, make_table, sel_id


class SendersPage(QWidget):
    changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        bar = QHBoxLayout()
        for text, fn, name in [("إضافة جهة", self.add, "primary"), ("تعديل", self.edit, ""),
                               ("استيراد Excel/CSV", self.import_file, ""),
                               ("إيقاف / تفعيل", self.toggle, ""), ("حذف", self.delete, "danger")]:
            b = QPushButton(text)
            if name:
                b.setObjectName(name)
            b.clicked.connect(fn)
            bar.addWidget(b)
        bar.addStretch()
        lay.addLayout(bar)
        self.t = make_table(["الاسم", "التصنيف", "الهاتف", "العنوان", "المراسلات", "الحالة"])
        self.t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.t.doubleClicked.connect(self.edit)
        lay.addWidget(self.t)

    def refresh(self):
        with db() as c:
            rows = c.execute("SELECT s.*, (SELECT COUNT(*) FROM mail WHERE sender_id=s.id) AS n "
                             "FROM senders s ORDER BY s.category, s.name").fetchall()
        self.t.setRowCount(len(rows))
        for r, s in enumerate(rows):
            cells = [item(s["name"]), item(s["category"], True), item(s["phone"]),
                     item(s["address"]), item(s["n"], True),
                     item("فعّالة" if s["active"] else "موقوفة", True)]
            for c, it in enumerate(cells):
                self.t.setItem(r, c, it)
            self.t.item(r, 0).setData(Qt.UserRole, s["id"])
            self.t.item(r, 0).setData(Qt.UserRole + 1, s["n"])
            if not s["active"]:
                for c in range(6):
                    self.t.item(r, c).setForeground(QBrush(QColor("#A8A7A0")))

    def _row(self, sid):
        with db() as c:
            return c.execute("SELECT * FROM senders WHERE id=?", (sid,)).fetchone()

    def add(self):
        d = SenderDialog(self)
        if d.exec_() == QDialog.Accepted:
            add_sender(d.values())
            self.refresh()
            self.changed.emit()

    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "استيراد جهات", "", "Excel/CSV (*.xlsx *.xlsm *.csv)")
        if not path:
            return
        try:
            rows = read_sender_import_file(path)
        except Exception as e:
            QMessageBox.warning(self, "تعذّر الاستيراد", str(e))
            return
        if QMessageBox.question(
                self, "تأكيد الاستيراد",
                f"تم العثور على {len(rows)} جهة في الملف.\n"
                "ستُتخطى الأسماء المكررة. هل تتابع؟",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes) != QMessageBox.Yes:
            return
        summary = import_senders(rows)
        self.refresh()
        self.changed.emit()
        message = (f"تمت إضافة {summary['added']} جهة، وتخطي {summary['skipped']} مكررة.")
        if summary["similar"]:
            message += f"\nتنبيه: {summary['similar']} اسم مشابه جدًا لاسم موجود."
        if summary["errors"]:
            message += "\n\nأخطاء:\n" + "\n".join(summary["errors"][:8])
        QMessageBox.information(self, "نتيجة الاستيراد", message)

    def edit(self):
        sid = sel_id(self.t)
        if sid is None:
            return
        old = self._row(sid)
        d = SenderDialog(self, old)
        if d.exec_() != QDialog.Accepted:
            return
        v = d.values()
        if v["name"] != old["name"] and QMessageBox.question(
                self, "تأكيد", "سيُعاد تسمية مجلد الجهة وتحديث مسارات ملفاتها. هل تتابع؟",
                QMessageBox.Yes | QMessageBox.No) != QMessageBox.Yes:
            return
        err = rename_sender_folder(sid, old["name"], v["name"]) if v["name"] != old["name"] else None
        if err:
            QMessageBox.warning(self, "تعذّر التعديل", err)
            return
        with db() as c:
            c.execute("UPDATE senders SET name=?,category=?,address=?,phone=?,notes=? WHERE id=?",
                      (v["name"], v["category"], v["address"], v["phone"], v["notes"], sid))
        self.refresh()
        self.changed.emit()

    def toggle(self):
        sid = sel_id(self.t)
        if sid is not None:
            with db() as c:
                c.execute("UPDATE senders SET active=1-active WHERE id=?", (sid,))
            self.refresh()
            self.changed.emit()

    def delete(self):
        sid = sel_id(self.t)
        if sid is None:
            return
        with db() as c:
            linked = c.execute("SELECT COUNT(*) AS n FROM mail WHERE sender_id=?",
                               (sid,)).fetchone()["n"]
        if linked > 0:
            QMessageBox.information(self, "لا يمكن الحذف",
                                    "هذه الجهة مرتبطة بمراسلات، ولا تُحذف.\nيمكنك إيقافها بزر «إيقاف / تفعيل».")
            return
        if QMessageBox.question(self, "تأكيد الحذف", "هل تريد حذف هذه الجهة؟",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            old = self._row(sid)
            with db() as c:
                c.execute("DELETE FROM senders WHERE id=?", (sid,))
            try:
                os.rmdir(os.path.join(
                    paths.ROOT, old["folder_name"] or safe_name(old["name"])))  # فقط إن كان فارغًا
            except OSError:
                pass
            self.refresh()
            self.changed.emit()


class DeptsPage(QWidget):
    changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        bar = QHBoxLayout()
        for text, fn, name in [("إضافة مصلحة", self.add, "primary"), ("تعديل", self.edit, ""),
                               ("إيقاف / تفعيل", self.toggle, ""), ("حذف", self.delete, "danger")]:
            b = QPushButton(text)
            if name:
                b.setObjectName(name)
            b.clicked.connect(fn)
            bar.addWidget(b)
        bar.addStretch()
        lay.addLayout(bar)
        self.t = make_table(["المصلحة", "الهاتف", "العنوان", "المراسلات", "الحالة"])
        self.t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.t.doubleClicked.connect(self.edit)
        lay.addWidget(self.t)

    def refresh(self):
        with db() as c:
            rows = c.execute("SELECT d.*, (SELECT COUNT(*) FROM mail WHERE dept_id=d.id) AS n "
                             "FROM departments d ORDER BY d.name").fetchall()
        self.t.setRowCount(len(rows))
        for r, d in enumerate(rows):
            for c, it in enumerate([item(d["name"]), item(d["phone"]), item(d["address"]),
                                    item(d["n"], True),
                                    item("فعّالة" if d["active"] else "موقوفة", True)]):
                self.t.setItem(r, c, it)
            self.t.item(r, 0).setData(Qt.UserRole, d["id"])
            self.t.item(r, 0).setData(Qt.UserRole + 1, d["n"])
            if not d["active"]:
                for c in range(5):
                    self.t.item(r, c).setForeground(QBrush(QColor("#A8A7A0")))

    def _row(self, did):
        with db() as c:
            return c.execute("SELECT * FROM departments WHERE id=?", (did,)).fetchone()

    def _save(self, fn):
        try:
            fn()
        except sqlite3.IntegrityError:
            QMessageBox.warning(self, "اسم مكرر", "توجد مصلحة بهذا الاسم مسبقًا.")
            return
        self.refresh()
        self.changed.emit()

    def add(self):
        d = DeptDialog(self)
        if d.exec_() == QDialog.Accepted:
            v = d.values()
            self._save(lambda: add_dept(v["name"], v["address"], v["phone"], v["notes"]))

    def edit(self):
        did = sel_id(self.t)
        if did is None:
            return
        d = DeptDialog(self, self._row(did))
        if d.exec_() != QDialog.Accepted:
            return
        v = d.values()

        def go():
            with db() as c:
                c.execute("UPDATE departments SET name=?,address=?,phone=?,notes=? WHERE id=?",
                          (v["name"], v["address"], v["phone"], v["notes"], did))
        self._save(go)

    def toggle(self):
        did = sel_id(self.t)
        if did is not None:
            def go():
                with db() as c:
                    c.execute("UPDATE departments SET active=1-active WHERE id=?", (did,))
            self._save(go)

    def delete(self):
        did = sel_id(self.t)
        if did is None:
            return
        with db() as c:
            linked = c.execute("SELECT COUNT(*) AS n FROM mail WHERE dept_id=?",
                               (did,)).fetchone()["n"]
        if linked > 0:
            QMessageBox.information(self, "لا يمكن الحذف",
                                    "هذه المصلحة مرتبطة بمراسلات.\nيمكنك إيقافها بدل حذفها.")
            return
        if QMessageBox.question(self, "تأكيد الحذف", "هل تريد حذف هذه المصلحة؟",
                                QMessageBox.Yes | QMessageBox.No,
                                QMessageBox.No) != QMessageBox.Yes:
            return

        def go():
            with db() as c:
                c.execute("DELETE FROM departments WHERE id=?", (did,))
        self._save(go)


class StatsPage(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("السنة:"))
        self.cmb_year = QComboBox()
        self.cmb_year.currentIndexChanged.connect(self._load)
        top.addWidget(self.cmb_year)
        top.addStretch()
        lay.addLayout(top)
        row = QHBoxLayout()
        self.lbl = {}
        for key in ("need", "none", "done"):
            self.lbl[key] = QLabel()
            self.lbl[key].setObjectName("stat")
            self.lbl[key].setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            row.addWidget(self.lbl[key])
        lay.addLayout(row)
        body = QHBoxLayout()
        self.t_month = make_table(["الشهر", "العدد", ""])
        self.t_month.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.t_top = make_table(["أكثر الجهات إرسالًا", "العدد"])
        self.t_top.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        body.addWidget(self.t_month, 3)
        body.addWidget(self.t_top, 2)
        lay.addLayout(body, 1)

    def refresh(self):
        with db() as c:
            years = [r["year"] for r in c.execute("SELECT DISTINCT year FROM mail ORDER BY year DESC")]
        years = years or [date.today().year]
        cur = self.cmb_year.currentData()
        self.cmb_year.blockSignals(True)
        self.cmb_year.clear()
        for y in years:
            self.cmb_year.addItem(str(y), y)
        i = self.cmb_year.findData(cur)
        self.cmb_year.setCurrentIndex(max(0, i))
        self.cmb_year.blockSignals(False)
        self._load()

    def _load(self):
        y = self.cmb_year.currentData()
        if y is None:
            return
        with db() as c:
            st = {r["reply_status"]: r["n"] for r in c.execute(
                "SELECT reply_status, COUNT(*) AS n FROM mail WHERE year=? GROUP BY reply_status", (y,))}
            mon = {int(r["m"]): r["n"] for r in c.execute(
                "SELECT substr(received_date,6,2) AS m, COUNT(*) AS n FROM mail WHERE year=? GROUP BY m", (y,))}
            top = c.execute("SELECT s.name, COUNT(*) AS n FROM mail m JOIN senders s ON s.id=m.sender_id "
                            "WHERE m.year=? GROUP BY s.id ORDER BY n DESC LIMIT 8", (y,)).fetchall()
        for k in ("need", "none", "done"):
            self.lbl[k].setText(f"{REPLY[k]}\n{st.get(k, 0)}")
        mx = max(mon.values()) if mon else 1
        self.t_month.setRowCount(12)
        for m in range(12):
            self.t_month.setItem(m, 0, item(MONTHS_AR[m]))
            self.t_month.setItem(m, 1, item(mon.get(m + 1, 0), True))
            bar = QProgressBar()
            bar.setRange(0, mx)
            bar.setValue(mon.get(m + 1, 0))
            bar.setTextVisible(False)
            self.t_month.setCellWidget(m, 2, bar)
        self.t_top.setRowCount(len(top))
        for r, t in enumerate(top):
            self.t_top.setItem(r, 0, item(t["name"]))
            self.t_top.setItem(r, 1, item(t["n"], True))


class SettingsPage(QWidget):
    password_requested = pyqtSignal()

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(14)
        title = QLabel("الإعدادات")
        title.setObjectName("title")
        lay.addWidget(title)
        self.lbl_root = QLabel()
        self.lbl_backup = QLabel()
        self.lbl_last_backup = QLabel()
        for lbl in (self.lbl_root, self.lbl_backup, self.lbl_last_backup):
            lbl.setWordWrap(True)
            lay.addWidget(lbl)
        b_pw = QPushButton("تغيير كلمة سر البريد السري")
        b_pw.setIcon(make_nav_icon("lock"))
        b_pw.setIconSize(QSize(20, 20))
        b_pw.clicked.connect(self.password_requested.emit)
        lay.addWidget(b_pw)
        lay.addStretch()

    def refresh(self):
        self.lbl_root.setText(f"المجلد الرئيسي: {paths.ROOT}")
        self.lbl_backup.setText(f"مجلد النسخ الاحتياطي: {paths.BACKUP_DIR}")
        last = get_setting("last_backup") or "لا توجد"
        self.lbl_last_backup.setText(f"آخر نسخة احتياطية: {last.replace('T', ' ')}")
