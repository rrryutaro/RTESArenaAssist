from __future__ import annotations
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget
import i18n_helper as i18n
from door_keys import DISPLAY_OVERLAY_SIDE, DISPLAY_OVERLAY_TOP, key_images
from obs_overlay import ObsOverlayWindow
from spell_effects import SpellEffectRow
STYLES = ('A', 'B', 'C', 'D', 'E', 'F')
MAX_PAINT_SCALE = 1.1
_ROW_WIDTH = {'A': 208, 'B': 216, 'C': 170, 'D': 204, 'E': 218, 'F': 204}
_KEY_SCALE = 2
_KEY_STEP = 22
_KEY_SLOT_W = 52
_KEY_CARD_MIN_H = 38
_KEY_SIDE_W = 60

class SpellEffectOverlay(ObsOverlayWindow, QWidget):

    def __init__(self, owner=None):
        super().__init__(owner)
        self._capture_host = None
        self.init_obs_window('RTESArenaAssist 持続魔法オーバーレイ')
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._capture_window_ready = False
        self._rows: list[SpellEffectRow] = []
        self._style = 'E'
        self._top_offset = 10
        self._keys: tuple[int, ...] = ()
        self._key_mode: str | None = None
        self.hide()

    def set_capture_host(self, host) -> None:
        if host is self._capture_host:
            return
        self.hide()
        old_host = self._capture_host
        self._capture_host = host
        if old_host is not None:
            old_host.set_spell_active(False)

    def render(self, rows: list[SpellEffectRow], *, style: str, rect: tuple[int, int, int, int], foreground: bool=True, keys: tuple[int, ...]=(), key_mode: str | None=None) -> None:
        left, top, right, bottom = rect
        if not rows or right <= left or bottom <= top:
            self.clear()
            return
        self._rows = rows[:8]
        self._keys = tuple(keys)
        self._key_mode = key_mode if key_mode in (DISPLAY_OVERLAY_TOP, DISPLAY_OVERLAY_SIDE) else None
        self._style = style if style in STYLES else 'E'
        self._top_offset = 10
        if self._capture_host is None:
            self.setGeometry(left, top, right - left, bottom - top)
        self._capture_window_ready = True
        if self._capture_host is not None:
            self._capture_host.set_spell_active(True, foreground=foreground, spell_overlay=self, client_rect=rect)
        else:
            self.show_for_game(foreground=foreground)
        self.update()

    def clear(self) -> None:
        self._rows = []
        self._keys = ()
        if self._capture_host is not None:
            self.hide()
            self._capture_host.set_spell_active(False)
        else:
            self.show_blank_or_hide(ready=self._capture_window_ready)

    def reset(self) -> None:
        self._rows = []
        self._keys = ()
        self._capture_window_ready = False
        self.hide()
        if self._capture_host is not None:
            self._capture_host.set_spell_active(False)

    def _text(self, painter: QPainter, rect: QRectF, text: str, *, size: int=12, bold: bool=False, color: str='#f3f8f9', align=Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft) -> None:
        font = QFont('Yu Gothic UI')
        families = i18n.ui_font_families()
        if families:
            font.setFamilies(families)
        font.setPixelSize(size)
        font.setBold(bold)
        painter.setFont(font)
        painter.setPen(QColor(color))
        painter.drawText(rect, align, text)

    @staticmethod
    def _card(painter: QPainter, box: QRectF) -> None:
        painter.setPen(QPen(QColor(238, 237, 220, 110), 0.7))
        painter.setBrush(QColor(9, 13, 19, 215))
        painter.drawRoundedRect(box, 6, 6)

    def _icon(self, painter: QPainter, x: float, y: float, size: float, row: SpellEffectRow, *, radial: bool=False) -> None:
        box = QRectF(x, y, size, size)
        painter.setPen(QPen(QColor(row.color), 1.2))
        painter.setBrush(QColor(row.color).darker(250))
        painter.drawEllipse(box)
        self._text(painter, box, row.glyph, size=round(size * 0.55), bold=True, color=row.color, align=Qt.AlignmentFlag.AlignCenter)
        if radial and row.ratio is not None:
            elapsed = 1.0 - row.ratio
            if elapsed > 0:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(3, 6, 10, 175))
                painter.drawPie(box, 90 * 16, -round(elapsed * 360 * 16))

    @staticmethod
    def _meter(painter: QPainter, x: float, y: float, width: float, row: SpellEffectRow, *, height: float=5) -> None:
        if row.ratio is None:
            return
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(53, 62, 72, 225))
        painter.drawRoundedRect(QRectF(x, y, width, height), 2, 2)
        painter.setBrush(QColor(row.color))
        painter.drawRoundedRect(QRectF(x, y, max(0.0, width * row.ratio), height), 2, 2)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(_event.rect(), Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        self.paint_rows(painter, self.width(), self.height())
        painter.end()

    def paint_rows(self, painter: QPainter, width: int, height: int) -> None:
        if not self._rows or width <= 0 or height <= 0:
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        scale = min(width / 640, height / 400, MAX_PAINT_SCALE)
        painter.scale(scale, scale)
        style = self._style
        y_base = self._top_offset
        row_width = _ROW_WIDTH.get(style, _ROW_WIDTH['E'])
        keys = self._keys if self._key_mode else ()
        if keys and self._key_mode == DISPLAY_OVERLAY_TOP:
            y_base += self._paint_key_row(painter, 12, y_base, row_width, keys) + 3
        if keys and self._key_mode == DISPLAY_OVERLAY_SIDE:
            self._paint_key_column(painter, 12 + row_width + 6, self._top_offset, keys)
        for index, row in enumerate(self._rows):
            if style == 'D':
                x = 12 + index % 4 * 52
                y = y_base + index // 4 * 66
                self._card(painter, QRectF(x, y, 48, 61))
                self._icon(painter, x + 6, y + 3, 36, row, radial=True)
                self._text(painter, QRectF(x + 2, y + 40, 44, 18), row.value, size=10, color=row.color, align=Qt.AlignmentFlag.AlignCenter)
                continue
            if style == 'F':
                x = 12 + index % 2 * 104
                y = y_base + index // 2 * 38
                self._card(painter, QRectF(x, y, 100, 34))
                self._icon(painter, x + 4, y + 4, 25, row)
                self._text(painter, QRectF(x + 32, y + 2, 65, 30), row.value, size=11, bold=True, color=row.color)
                continue
            height = {'A': 31, 'B': 39, 'C': 36, 'E': 38}[style]
            y = y_base + index * (height + 3)
            width = {'A': 208, 'B': 216, 'C': 170, 'E': 218}[style]
            self._card(painter, QRectF(12, y, width, height))
            if style == 'A':
                self._text(painter, QRectF(22, y + 2, 117, 27), row.name)
                self._text(painter, QRectF(139, y + 2, 73, 27), row.value, size=11, bold=True, color=row.color, align=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            elif style == 'B':
                self._text(painter, QRectF(22, y + 3, 116, 22), row.name)
                self._text(painter, QRectF(140, y + 3, 78, 22), row.value, size=10, color=row.color, align=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self._meter(painter, 22, y + 29, 194, row, height=5)
            elif style == 'C':
                self._icon(painter, 18, y + 4, 28, row)
                self._text(painter, QRectF(51, y + 2, 127, 17), row.value, size=10, color=row.color)
                self._meter(painter, 51, y + 24, 120, row, height=6)
            else:
                self._icon(painter, 18, y + 5, 28, row)
                self._text(painter, QRectF(53, y + 2, 102, 25), row.name, size=11, bold=True)
                self._text(painter, QRectF(152, y + 2, 74, 25), row.value, size=10, bold=True, color=row.color, align=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self._meter(painter, 53, y + 30, 166, row, height=4)

    def _paint_key_row(self, painter: QPainter, x: float, y: float, width: float, keys: tuple[int, ...]) -> float:
        images = key_images()
        label_w = 38
        per_line = max(1, int((width - label_w - 6) // _KEY_SLOT_W))
        lines = (len(keys) + per_line - 1) // per_line
        height = max(_KEY_CARD_MIN_H, 10 + lines * _KEY_STEP)
        self._card(painter, QRectF(x, y, width, height))
        self._text(painter, QRectF(x + 8, y + 2, label_w - 10, height - 4), i18n.tr('door_keys.label'), size=11, bold=True)
        top = y + (height - lines * _KEY_STEP) / 2
        for n, key in enumerate(keys):
            image = images.get(key)
            if image is None:
                continue
            kw = image.width() * _KEY_SCALE
            kh = image.height() * _KEY_SCALE
            kx = x + label_w + n % per_line * _KEY_SLOT_W
            ky = top + n // per_line * _KEY_STEP + (_KEY_STEP - kh) / 2
            painter.drawImage(QRectF(kx, ky, kw, kh), image)
        return height

    def _paint_key_column(self, painter: QPainter, x: float, y: float, keys: tuple[int, ...]) -> None:
        images = key_images()
        height = max(_KEY_CARD_MIN_H, 8 + len(keys) * _KEY_STEP)
        self._card(painter, QRectF(x, y, _KEY_SIDE_W, height))
        top = y + (height - len(keys) * _KEY_STEP) / 2
        for n, key in enumerate(keys):
            image = images.get(key)
            if image is None:
                continue
            kw = image.width() * _KEY_SCALE
            kh = image.height() * _KEY_SCALE
            painter.drawImage(QRectF(x + (_KEY_SIDE_W - kw) / 2, top + n * _KEY_STEP + (_KEY_STEP - kh) / 2, kw, kh), image)
__all__ = ['SpellEffectOverlay', 'STYLES']
