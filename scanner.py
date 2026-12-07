"""
الماسح الضوئي: WIA، المحاكاة، أخطاء الماسح، و ScanWorker (المسح في Thread).
"""

import os
import random
import tempfile
import uuid

from PyQt5.QtCore import QThread, pyqtSignal

from deps import Image, ImageDraw, WIA_OK, pythoncom, win32com
from config import SIMULATE_SCANNER


WIA_IPS_XRES, WIA_IPS_YRES, WIA_IPS_CUR_INTENT = 6147, 6148, 6146
WIA_IPS_XPOS, WIA_IPS_YPOS, WIA_IPS_XEXTENT, WIA_IPS_YEXTENT = 6149, 6150, 6151, 6152
WIA_DPS_CAPS, WIA_DPS_SELECT, WIA_DPS_PAGES = 3086, 3088, 3096
HANDLING_FEEDER, HANDLING_FLATBED = 1, 2
WIA_ERR = {
    0x80210002: "انحشار ورق في الماسح. أخرج الورقة ثم أعد المحاولة.",
    0x80210003: "الصينية فارغة. ضع الأوراق ثم أعد المحاولة.",
    0x80210004: "مشكلة في الورق (تحقق من وضعه).",
    0x80210005: "الماسح غير متصل أو مطفأ.",
    0x80210006: "الماسح مشغول. انتظر لحظات ثم أعد المحاولة.",
    0x80210007: "الماسح يسخن. انتظر لحظات ثم أعد المحاولة.",
    0x80210008: "الماسح يحتاج تدخلًا. راجع شاشته.",
    0x8021000A: "غطاء الماسح مفتوح.",
    0x80210015: "لم يُعثر على الماسح. تحقق من التوصيل والتعريف.",
    0x80070050: "تعذّر حفظ ملف مؤقت. أعد المحاولة.",
}
NO_SCANNER = "لا يوجد ماسح"


def simulating():
    return SIMULATE_SCANNER or not WIA_OK


def hresult(e):
    """يستخرج رمز الخطأ الحقيقي من استثناء COM."""
    try:
        ei = e.excepinfo
        if ei and ei[5]:
            return ei[5] & 0xFFFFFFFF
    except Exception:
        pass
    try:
        return e.hresult & 0xFFFFFFFF
    except Exception:
        return 0


def wia_get(obj, pid):
    try:
        for i in range(1, obj.Properties.Count + 1):
            p = obj.Properties.Item(i)
            if p.PropertyID == pid:
                return p.Value
    except Exception:
        pass
    return None


def wia_set(obj, pid, value):
    try:
        for i in range(1, obj.Properties.Count + 1):
            p = obj.Properties.Item(i)
            if p.PropertyID == pid:
                p.Value = value
                return True
    except Exception:
        pass
    return False


def wia_max(obj, pid):
    try:
        for i in range(1, obj.Properties.Count + 1):
            p = obj.Properties.Item(i)
            if p.PropertyID == pid:
                return p.SubTypeMax
    except Exception:
        pass
    return None


def _wia_find(dm, name):
    for i in range(1, dm.DeviceInfos.Count + 1):
        if dm.DeviceInfos.Item(i).Properties("Name").Value == name:
            return dm.DeviceInfos.Item(i)
    return None


def list_wia_devices():
    if simulating():
        return ["ماسح وهمي (محاكاة)"]
    try:
        pythoncom.CoInitialize()
        dm = win32com.client.Dispatch("WIA.DeviceManager")
        return [dm.DeviceInfos.Item(i).Properties("Name").Value
                for i in range(1, dm.DeviceInfos.Count + 1)]
    except Exception:
        return []
    finally:
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


def probe_scanner(name):
    """قدرات الماسح: زجاج و/أو تغذية تلقائية."""
    if simulating():
        return dict(flatbed=True, feeder=True)
    try:
        pythoncom.CoInitialize()
        info = _wia_find(win32com.client.Dispatch("WIA.DeviceManager"), name)
        caps = wia_get(info.Connect(), WIA_DPS_CAPS) if info else None
    except Exception:
        caps = None
    finally:
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass
    if caps is None:
        return dict(flatbed=True, feeder=False)       # مثل Canon MF3010
    return dict(flatbed=bool(caps & HANDLING_FLATBED) or not caps & HANDLING_FEEDER,
                feeder=bool(caps & HANDLING_FEEDER))


class ScanWorker(QThread):
    """المسح في Thread منفصل (COM يُهيَّأ داخله). كل صفحة تُحفظ PNG مؤقتًا على القرص."""
    page = pyqtSignal(str, int)        # مسار الصفحة، الدقة
    progress = pyqtSignal(str)
    done = pyqtSignal(int)             # عدد الصفحات
    failed = pyqtSignal(str)

    def __init__(self, workdir, dev_name, mode, dpi, color, simulate, start_no=1):
        super().__init__()
        self.workdir, self.dev_name, self.mode = workdir, dev_name, mode
        self.dpi, self.color, self.simulate, self.start_no = dpi, color, simulate, start_no
        self._stop_requested = False

    def request_stop(self):
        """إيقاف بعد الصفحة الجارية؛ لا يمكن مقاطعة Transfer الحالي في WIA."""
        self._stop_requested = True

    def run(self):
        try:
            self.done.emit(self._sim() if self.simulate else self._wia())
        except Exception as e:
            code = hresult(e)
            self.failed.emit(WIA_ERR.get(code) or str(e))

    def _out(self):
        return os.path.join(self.workdir, uuid.uuid4().hex + ".png")

    def _sim(self):
        n_pages = 6 if self.mode == "feeder" else 1
        done_pages = 0
        for k in range(n_pages):
            if self._stop_requested:
                break
            no = self.start_no + k
            self.progress.emit(f"محاكاة: مسح الصفحة {no} ...")
            w, h = 620, 877
            img = Image.new("L" if self.color == "Gray" else "RGB", (w, h), "white")
            d, rnd = ImageDraw.Draw(img), random.Random(no * 7 + 3)
            d.rectangle([40, 40, w - 40, 110], outline=0, width=2)
            d.text((56, 66), f"SIMULATED SCAN  -  PAGE {no}", fill=0)
            for y in range(150, h - 90, 24):
                d.rectangle([60, y, 60 + rnd.randint(200, w - 130), y + 9], fill=110)
            path = self._out()
            img.save(path, "PNG", compress_level=1)
            self.page.emit(path, self.dpi)
            done_pages += 1
            for _ in range(5 if self.mode == "feeder" else 1):
                if self._stop_requested:
                    break
                self.msleep(50)
        return done_pages

    def _wia(self):
        pythoncom.CoInitialize()
        try:
            self.progress.emit("جارٍ الاتصال بالماسح ...")
            info = _wia_find(win32com.client.Dispatch("WIA.DeviceManager"), self.dev_name)
            if info is None:
                raise RuntimeError("لم يُعثر على الماسح المحدد. اضغط زر التحديث.")
            dev = info.Connect()
            feeder = self.mode == "feeder"
            if wia_get(dev, WIA_DPS_CAPS) is not None:
                wia_set(dev, WIA_DPS_SELECT, HANDLING_FEEDER if feeder else HANDLING_FLATBED)
                wia_set(dev, WIA_DPS_PAGES, 1)           # صفحة واحدة لكل Transfer
            item = dev.Items.Item(1)
            # الدقة أولًا، ثم نقطة البداية، ثم أقصى مساحة يسمح بها الماسح (A4 كاملة)
            wia_set(item, WIA_IPS_XRES, self.dpi)
            wia_set(item, WIA_IPS_YRES, self.dpi)
            wia_set(item, WIA_IPS_CUR_INTENT, 2 if self.color == "Gray" else 1)
            wia_set(item, WIA_IPS_XPOS, 0)
            wia_set(item, WIA_IPS_YPOS, 0)
            xm, ym = wia_max(item, WIA_IPS_XEXTENT), wia_max(item, WIA_IPS_YEXTENT)
            if not (xm and ym):
                xm, ym = int(210 / 25.4 * self.dpi), int(297 / 25.4 * self.dpi)
            wia_set(item, WIA_IPS_XEXTENT, xm)
            wia_set(item, WIA_IPS_YEXTENT, ym)
            n = 0
            while True:
                if self._stop_requested:
                    break
                self.progress.emit(f"جارٍ مسح الصفحة {self.start_no + n} ...")
                try:
                    wia_img = item.Transfer()
                except Exception as e:
                    if feeder and n > 0 and hresult(e) == 0x80210003:
                        break                            # انتهت الأوراق: نهاية عادية
                    raise
                fd, tmp = tempfile.mkstemp(suffix=".bmp")
                os.close(fd)
                os.remove(tmp)                           # WIA.SaveFile يفشل إن كان الملف موجودًا
                wia_img.SaveFile(tmp)
                with Image.open(tmp) as src_img:
                    img = src_img.convert("L" if self.color == "Gray" else "RGB")
                path = self._out()
                img.save(path, "PNG", compress_level=1)
                img.close()
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                self.page.emit(path, self.dpi)
                n += 1
                if not feeder:
                    break
            return n
        finally:
            pythoncom.CoUninitialize()
