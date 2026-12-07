"""اختبار تلقائي سريع: python tests/smoke_test.py
يعمل على مجلد مؤقت ببيانات تجريبية ولا يلمس بياناتك، وبماسح وهمي."""
import os, sys, re, shutil, tempfile, traceback
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PyQt5.QtWidgets import QApplication, QDialog, QMessageBox
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
import paths, database, sample_data, repository
from ui.main_window import MainWindow
from ui.scan_dialog import ScanDialog
from ui.dialogs import MailDialog
app = QApplication(sys.argv); app.setLayoutDirection(Qt.RightToLeft)
fails = []
def step(name, fn):
    try:
        r = fn(); print("OK  ", name, "->", r if r is not None else ""); return r
    except Exception:
        fails.append(name); print("FAIL", name); traceback.print_exc(limit=5)
step("setup", lambda: (paths.setup_paths(tempfile.mkdtemp(prefix="inmail_test_")), database.init_db(), sample_data.seed_sample()) and None)
print("paths.ROOT =", paths.ROOT, "| DB exists:", os.path.exists(paths.DB_PATH))
last = step("backup", database.weekly_backup)
print("backup dir has files:", os.path.isdir(paths.BACKUP_DIR) and len(os.listdir(paths.BACKUP_DIR)))
w = step("MainWindow", lambda: MainWindow(last)); w.show(); app.processEvents()
step("rows", lambda: w.table.rowCount())
step("status shows root", lambda: paths.ROOT in w.statusBar().currentMessage())
def navs():
    for d in ["cat:", "page:1", "page:2", "page:3", "page:4", "cat:"]:
        w._on_nav(d); app.processEvents()
step("navigate all pages", navs)
step("settings page shows paths", lambda: (w.settings_page.refresh(), paths.ROOT in w.settings_page.lbl_root.text())[1])
step("select + search", lambda: (w.table.setCurrentCell(0,0), w.search.setText("المال"), w.table.rowCount(), w.search.setText(""))[2])
d = step("ScanDialog", lambda: ScanDialog(w)); d.show()
def wait():
    while d.worker and d.worker.isRunning(): QTest.qWait(50)
    QTest.qWait(150)
step("feeder scan", lambda: (d._start_scan("feeder"), wait(), len(d.pages))[2])
step("glass scan", lambda: (d._start_scan("glass"), wait(), len(d.pages))[2])
saved = []; d.mail_saved.connect(saved.append)
def fake(self):
    self.cmb_sender.setCurrentIndex(0); self.ed_subject.setText("اختبار بعد التقسيم"); return QDialog.Accepted
MailDialog.exec_ = fake
def save():
    for i in (0,1,2): d.grid.item(i).setSelected(True)
    d._save_selected(); return saved[-1] if saved else None
mid = step("save mail from scan", save)
if mid:
    mail = repository.get_mail(mid); pth = paths.full_path(mail["rel_path"])
    step("pdf exists + pages", lambda: (os.path.exists(pth), re.findall(rb"/Count (\d+)", open(pth,'rb').read())))
    step("open mail in main window", lambda: (w._refresh_all(mid), w.current_id)[1])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
step("close scan dialog", lambda: d.reject())
step("edit dialog builds", lambda: MailDialog(w, repository.get_mail(mid)).lbl_num.text() if mid else None)
for nm in ("senders_page","depts_page","stats_page"):
    step("refresh "+nm, getattr(w, nm).refresh)
step("password roundtrip", lambda: (__import__("security").set_password("x1"), __import__("security").check_password("x1"), __import__("security").check_password("no")))
print("FAILED STEPS:", fails or "none")
shutil.rmtree(paths.ROOT, ignore_errors=True)
sys.exit(1 if fails else 0)
