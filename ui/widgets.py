"""
عناصر واجهة مشتركة: حقول التاريخ، جداول، رأس الجدول بفلاتر Excel.
"""

from datetime import date

from PyQt5.QtCore import QDate, QLocale, QPoint, QRect, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPolygon
from PyQt5.QtWidgets import (
    QAbstractItemView, QCheckBox, QDateEdit, QDialog, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QPushButton, QStyle,
    QStyleOptionHeader, QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout,
    QWidget
)


def opt_date(value=""):
    """حقل تاريخ اختياري: الحد الأدنى يعني (فارغ)."""
    d = QDateEdit()
    d.setCalendarPopup(True)
    d.setDisplayFormat("yyyy-MM-dd")
    d.setLocale(QLocale(QLocale.English))
    d.setMinimumDate(QDate(2000, 1, 1))
    d.setSpecialValueText("—")
    d.setDate(QDate.fromString(value, "yyyy-MM-dd") if value else d.minimumDate())
    return d


def opt_val(d):
    return "" if d.date() == d.minimumDate() else d.date().toString("yyyy-MM-dd")


def with_clear(d):
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    b = QToolButton()
    b.setText("مسح")
    b.clicked.connect(lambda: d.setDate(d.minimumDate()))
    h.addWidget(d, 1)
    h.addWidget(b)
    return w


class RefNoEdit(QLineEdit):
    """رقم مراسلة بصيغة رقم/سنة: المؤشر في الجزء الأول والسنة الحالية جاهزة وقابلة للتعديل."""

    def __init__(self, value="", parent=None):
        super().__init__(parent)
        self.setLayoutDirection(Qt.LeftToRight)
        self.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.setPlaceholderText(f"11/{date.today().year}")
        self.set_ref(value)

    def set_ref(self, value):
        value = (value or "").strip()
        if not value:
            text = f"/{date.today().year}"
        elif "/" in value:
            text = value
        else:
            text = f"{value}/{date.today().year}"
        self.setText(text)
        self.setCursorPosition(0)

    def value(self):
        text = self.text().strip()
        number, sep, year = text.partition("/")
        if not number.strip():
            return ""
        return f"{number.strip()}/{year.strip()}" if sep and year.strip() else number.strip()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        if self.text().startswith("/"):
            self.setCursorPosition(0)

    def keyPressEvent(self, event):
        text = self.text()
        pos = self.cursorPosition()
        slash = text.find("/")
        if event.text() == "/":
            if slash >= 0:
                self.setCursorPosition(slash + 1)
            return
        if event.key() == Qt.Key_Backspace and slash >= 0 and pos == slash + 1:
            self.setCursorPosition(slash)
            return
        if event.key() == Qt.Key_Delete and slash >= 0 and pos == slash:
            return
        if event.text() and not event.text().isdigit() \
                and event.key() not in (Qt.Key_Backspace, Qt.Key_Delete,
                                        Qt.Key_Left, Qt.Key_Right, Qt.Key_Home,
                                        Qt.Key_End, Qt.Key_Tab, Qt.Key_Backtab):
            return
        super().keyPressEvent(event)


def make_table(headers):
    t = QTableWidget()
    t.setLayoutDirection(Qt.RightToLeft)
    t.setWordWrap(True)
    t.setColumnCount(len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.verticalHeader().setVisible(False)
    t.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    t.horizontalHeader().setStretchLastSection(True)
    return t


def item(text, center=False):
    it = QTableWidgetItem(str(text))
    it.setTextAlignment(Qt.AlignVCenter | Qt.AlignLeft)  # يمين في RTL
    return it


def sel_id(table):
    rows = table.selectionModel().selectedRows()
    r = rows[0].row() if rows else table.currentRow()
    return table.item(r, 0).data(Qt.UserRole) if r >= 0 and table.item(r, 0) else None


class ExcelFilterHeader(QHeaderView):
    """رأس جدول بزر تصفية صغير، والترتيب للتواريخ فقط، وقائمة سياق للحذف."""
    filter_clicked = pyqtSignal(int)
    clear_sort_requested = pyqtSignal()
    clear_filter_requested = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(Qt.Horizontal, parent)
        self.filter_columns = set()
        self.active_filters = set()
        self.sortable_columns = set()
        self.setSectionsClickable(True)
        self.setHighlightSections(False)
        # AlignLeft تعني جهة البداية، وهي اليمين في الواجهة العربية RTL
        self.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.setMinimumHeight(52)

    def _button_rect(self, logical_index):
        x = self.sectionViewportPosition(logical_index)
        return QRect(x + 5, (self.height() - 18) // 2, 18, 18)

    def paintSection(self, painter, rect, logical_index):
        # خلفية القسم ثم عنوان ملتف wrap حتى لا يزيد العرض الإجمالي
        option = QStyleOptionHeader()
        self.initStyleOption(option)
        option.rect = rect
        option.section = logical_index
        option.text = ""
        self.style().drawControl(QStyle.CE_HeaderSection, option, painter, self)
        label = self.model().headerData(logical_index, Qt.Horizontal) or ""
        text_rect = QRect(rect)
        text_rect.adjust(28 if logical_index in self.filter_columns else 6, 3, -8, -3)
        painter.save()
        painter.setClipping(False)
        painter.setPen(QColor("#5F5E5A"))
        painter.setFont(self.font())
        painter.drawText(text_rect,
                         Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap,
                         str(label))
        if self.sortIndicatorSection() == logical_index:
            cx = rect.x() + rect.width() - 7
            cy = rect.center().y()
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#534AB7"))
            if self.sortIndicatorOrder() == Qt.AscendingOrder:
                points = [QPoint(cx - 3, cy + 2), QPoint(cx + 3, cy + 2), QPoint(cx, cy - 3)]
            else:
                points = [QPoint(cx - 3, cy - 2), QPoint(cx + 3, cy - 2), QPoint(cx, cy + 3)]
            painter.drawPolygon(QPolygon(points))
        painter.restore()
        if logical_index not in self.filter_columns:
            return
        button = QRect(rect.x() + 5, rect.y() + (rect.height() - 18) // 2, 18, 18)
        active = logical_index in self.active_filters
        painter.save()
        painter.setClipping(False)   # رسم القسم الأساسي قد يترك منطقة قص فارغة
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QColor("#534AB7" if active else "#C8C6BC"))
        painter.setBrush(QColor("#534AB7" if active else "#FFFFFF"))
        painter.drawRoundedRect(button, 4, 4)
        # سهم صغير مرسوم بدقة بدل حرف كبير
        cx, cy = button.center().x(), button.center().y()
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#FFFFFF" if active else "#534AB7"))
        painter.drawPolygon(QPolygon([
            QPoint(cx - 3, cy - 2), QPoint(cx + 4, cy - 2), QPoint(cx, cy + 3)]))
        painter.restore()

    def mousePressEvent(self, event):
        logical_index = self.logicalIndexAt(event.pos())
        if (logical_index in self.filter_columns
                and self._button_rect(logical_index).contains(event.pos())):
            self.filter_clicked.emit(logical_index)
            event.accept()
            return
        super().mousePressEvent(event)

    def contextMenuEvent(self, event):
        logical_index = self.logicalIndexAt(event.pos())
        if logical_index < 0:
            return
        menu = QMenu(self)
        menu.setLayoutDirection(Qt.RightToLeft)
        act_sort = menu.addAction("حذف الترتيب")
        act_sort.setEnabled(self.sortIndicatorSection() >= 0)
        act_sort.triggered.connect(self.clear_sort_requested.emit)
        act_filter = menu.addAction("حذف الفلتر")
        act_filter.setEnabled(logical_index in self.active_filters)
        act_filter.triggered.connect(
            lambda _checked=False, col=logical_index:
            self.clear_filter_requested.emit(col))
        menu.exec_(event.globalPos())


class HeaderFilterPopup(QDialog):
    """قائمة تصفية متعددة الاختيار مثل Excel، بحث وتحديد الكل وعدّاد اختيار."""

    def __init__(self, parent, title, options, selected):
        super().__init__(parent, Qt.Popup)
        self.setObjectName("filterPopup")
        self.setWindowTitle(title)
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumWidth(320)
        self.options = options
        self._syncing = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(8)

        head = QHBoxLayout()
        lbl_title = QLabel(title)
        lbl_title.setObjectName("filterTitle")
        head.addWidget(lbl_title, 1)
        self.lbl_count = QLabel()
        self.lbl_count.setObjectName("filterCount")
        head.addWidget(self.lbl_count)
        lay.addLayout(head)

        self.search = QLineEdit()
        self.search.setPlaceholderText("بحث في القيم...")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter_items)
        self.search.returnPressed.connect(self._apply)
        lay.addWidget(self.search)

        self.chk_all = QCheckBox("(تحديد الكل)")
        self.chk_all.setTristate(True)
        self.chk_all.stateChanged.connect(self._all_changed)
        lay.addWidget(self.chk_all)

        self.list = QListWidget()
        self.list.setObjectName("filterList")
        self.list.setMaximumHeight(300)
        self.list.setAlternatingRowColors(False)
        for value, label in options:
            it = QListWidgetItem(label)
            it.setData(Qt.UserRole, value)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if value in selected else Qt.Unchecked)
            it.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            self.list.addItem(it)
        self.list.itemChanged.connect(self._sync_state)
        self.list.itemDoubleClicked.connect(self._toggle_item)
        lay.addWidget(self.list)

        self.lbl_error = QLabel("")
        self.lbl_error.setStyleSheet("color:#A32D2D;")
        self.lbl_error.hide()
        lay.addWidget(self.lbl_error)

        row = QHBoxLayout()
        b_clear = QPushButton("مسح التصفية")
        b_clear.setObjectName("filterClear")
        b_clear.clicked.connect(self._clear_filter)
        row.addWidget(b_clear)
        row.addStretch()
        b_cancel = QPushButton("إلغاء")
        b_cancel.clicked.connect(self.reject)
        row.addWidget(b_cancel)
        b_apply = QPushButton("تطبيق")
        b_apply.setObjectName("primary")
        b_apply.setDefault(True)
        b_apply.clicked.connect(self._apply)
        row.addWidget(b_apply)
        lay.addLayout(row)

        self._sync_state()
        self.search.setFocus()

    def _visible_items(self):
        return [self.list.item(i) for i in range(self.list.count())
                if not self.list.item(i).isHidden()]

    def _filter_items(self, text):
        text = text.strip().casefold()
        for i in range(self.list.count()):
            it = self.list.item(i)
            it.setHidden(bool(text) and text not in it.text().casefold())
        self._sync_state()

    def _all_changed(self, state):
        if self._syncing:
            return
        if state == Qt.PartiallyChecked:
            return
        self._syncing = True
        for it in self._visible_items():
            it.setCheckState(Qt.Checked if state == Qt.Checked else Qt.Unchecked)
        self._syncing = False
        self._sync_state()

    def _toggle_item(self, item):
        item.setCheckState(Qt.Unchecked if item.checkState() == Qt.Checked
                           else Qt.Checked)

    def _clear_filter(self):
        self._syncing = True
        for i in range(self.list.count()):
            self.list.item(i).setCheckState(Qt.Checked)
        self._syncing = False
        self.accept()       # تحديد كل القيم يعني بلا تصفية

    def _sync_state(self, *_):
        if self._syncing:
            return
        visible = self._visible_items()
        checked_visible = sum(it.checkState() == Qt.Checked for it in visible)
        self._syncing = True
        if visible and checked_visible == len(visible):
            self.chk_all.setCheckState(Qt.Checked)
        elif checked_visible == 0:
            self.chk_all.setCheckState(Qt.Unchecked)
        else:
            self.chk_all.setCheckState(Qt.PartiallyChecked)
        self._syncing = False
        self.lbl_count.setText(f"{len(self.selected_values())} من {len(self.options)} محددة")
        self.lbl_error.hide()

    def selected_values(self):
        return {self.list.item(i).data(Qt.UserRole)
                for i in range(self.list.count())
                if self.list.item(i).checkState() == Qt.Checked}

    def _apply(self):
        if not self.selected_values():
            self.lbl_error.setText("اختر قيمة واحدة على الأقل، أو اضغط «مسح التصفية».")
            self.lbl_error.show()
            return
        self.accept()
