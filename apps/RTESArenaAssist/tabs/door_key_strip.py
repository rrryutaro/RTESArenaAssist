from __future__ import annotations
from PySide6.QtCore import QEvent, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget
from door_keys import ORIENTATION_HORIZONTAL, key_images
_SCALE = 3
_PAD = 8
_GAP = 10
_LABEL_H = 20
_MARGIN = 6

def _label_text() -> str:
    try:
        import i18n_helper
        return i18n_helper.tr('door_keys.label')
    except Exception:
        return 'door_keys.label'

class DoorKeyStrip(QWidget):

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        font = QFont(self.font())
        font.setBold(True)
        self.setFont(font)
        self._keys: tuple[int, ...] = ()
        self._orientation = None
        self._places: list[QRectF] = []
        self._label_rect = QRectF()
        if parent is not None:
            parent.installEventFilter(self)
        self.hide()

    @property
    def keys(self) -> tuple[int, ...]:
        return self._keys

    def set_keys(self, keys: tuple[int, ...], orientation) -> None:
        self._keys = tuple(keys)
        self._orientation = orientation
        if not self._keys:
            self.hide()
            return
        self._relayout()
        self.show()
        self.raise_()
        self.update()

    def eventFilter(self, obj, event) -> bool:
        if obj is self.parent() and event.type() == QEvent.Type.Resize and self._keys:
            self._relayout()
            self.update()
        return False

    def _key_sizes(self) -> list[tuple[int, int]]:
        images = key_images()
        sizes = []
        for key in self._keys:
            image = images.get(key)
            if image is None:
                sizes.append((23 * _SCALE, 8 * _SCALE))
            else:
                sizes.append((image.width() * _SCALE, image.height() * _SCALE))
        return sizes

    def _max_width(self) -> int | None:
        parent = self.parent()
        width = parent.width() if parent is not None else 0
        return width - _MARGIN * 2 if width > _MARGIN * 4 else None

    def _relayout(self) -> None:
        sizes = self._key_sizes()
        label_w = self.fontMetrics().horizontalAdvance(_label_text()) + 6
        places: list[QRectF] = []
        if self._orientation == ORIENTATION_HORIZONTAL:
            row_h = max([_LABEL_H] + [h for _, h in sizes])
            left = _PAD + label_w + _GAP
            limit = self._max_width()
            x, y, right = (left, _PAD, left)
            for w, h in sizes:
                if limit is not None and x > left and (x + w + _PAD > limit):
                    x, y = (left, y + row_h + _GAP)
                places.append(QRectF(x, y + (row_h - h) / 2, w, h))
                right = max(right, x + w)
                x += w + _GAP
            width = right + _PAD
            height = y + row_h + _PAD
            self._label_rect = QRectF(_PAD, _PAD, label_w, row_h)
        else:
            width = _PAD * 2 + max([label_w] + [w for w, _ in sizes])
            y = _PAD + _LABEL_H + _GAP
            for w, h in sizes:
                places.append(QRectF((width - w) / 2, y, w, h))
                y += h + _GAP
            height = y - _GAP + _PAD
            self._label_rect = QRectF(0, _PAD, width, _LABEL_H)
        self._places = places
        self.setGeometry(_MARGIN, _MARGIN, int(width), int(height))

    def paintEvent(self, _event) -> None:
        if not self._keys:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(120, 140, 160), 1))
        painter.setBrush(QColor(20, 28, 40, 225))
        painter.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 4, 4)
        painter.setFont(self.font())
        painter.setPen(QColor('#dbe4f0'))
        horizontal = self._orientation == ORIENTATION_HORIZONTAL
        align = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft if horizontal else Qt.AlignmentFlag.AlignCenter
        painter.drawText(self._label_rect, align, _label_text())
        images = key_images()
        for key, rect in zip(self._keys, self._places):
            image = images.get(key)
            if image is not None:
                painter.drawImage(rect, image)
        painter.end()
__all__ = ['DoorKeyStrip']
