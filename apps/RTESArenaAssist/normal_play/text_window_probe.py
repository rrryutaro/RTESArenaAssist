from __future__ import annotations
import logging
import time
from active_template_reader import is_dialog_text_pointer
from assist_log import recog as _recog
from normal_play.c1_dialog_axis import area_of
_log = logging.getLogger('RTESArenaAssist')
_A846_OFFSET = 43078
_POPUP_FLAG_OFFSET = 31012
_FRAME_OFFSET = 36724

def _read(w, offset: int, size: int) -> int | None:
    try:
        raw = w._analyzer.read_bytes(w._anchor + offset, size)
    except (OSError, AttributeError, TypeError):
        return None
    if not isinstance(raw, (bytes, bytearray)) or len(raw) < size:
        return None
    return int.from_bytes(bytes(raw[:size]), 'little')
_UNPOINTED_HOLD_SEC = 1.0
_TEXT_AREAS = ((38434, 'dialog'), (33384, 'choice'), (39582, 'msg_buf'))
_HEAD_BYTES = 160

def _text_head(w, offset: int) -> str:
    try:
        raw = w._analyzer.read_bytes(w._anchor + offset, _HEAD_BYTES)
    except (OSError, AttributeError, TypeError):
        return 'n/a'
    if not isinstance(raw, (bytes, bytearray)):
        return 'n/a'
    raw = bytes(raw)
    body = raw.split(b'\x00', 1)[0]
    text = ''.join((chr(b) if 32 <= b < 127 else '.' for b in body[:120]))
    return '%r len=%d head=%s' % (text, len(body), raw[:8].hex())

def _note_unpointed_window(w, *, popup, ptr_area: str, a846, fg_ptr) -> None:
    unpointed = popup == 1 and ptr_area == '-' and (a846 is None or not a846 >> 8)
    if not unpointed:
        w._text_window_unpointed_since = None
        w._text_window_unpointed_logged = False
        return
    now = time.monotonic()
    since = getattr(w, '_text_window_unpointed_since', None)
    if since is None:
        w._text_window_unpointed_since = now
        return
    if getattr(w, '_text_window_unpointed_logged', False):
        return
    if now - since < _UNPOINTED_HOLD_SEC:
        return
    w._text_window_unpointed_logged = True
    _recog(_log, 'text window unpointed: held=%.2fs ptr=%s %s', now - since, '0x%04X' % fg_ptr if fg_ptr is not None else 'n/a', ' '.join(('%s(0x%04X)=%s' % (name, off, _text_head(w, off)) for off, name in _TEXT_AREAS)))

def note_text_window_signals(w, *, area: str | None, in_gameplay: bool, fg_ptr: int | None, overlay_gameplay: bool) -> None:
    a846 = _read(w, _A846_OFFSET, 2)
    popup = _read(w, _POPUP_FLAG_OFFSET, 1)
    frame = _read(w, _FRAME_OFFSET, 1)
    ptr_area = area_of(fg_ptr)
    if not ptr_area:
        ptr_area = 'dialog' if is_dialog_text_pointer(fg_ptr) else '-'
    key = (area if area else '-', bool(in_gameplay), ptr_area, None if a846 is None else bool(a846 >> 8), popup, None if frame is None else bool(frame), bool(overlay_gameplay))
    _note_unpointed_window(w, popup=popup, ptr_area=ptr_area, a846=a846, fg_ptr=fg_ptr)
    if getattr(w, '_text_window_probe_key', None) == key:
        return
    w._text_window_probe_key = key
    _recog(_log, 'text window signals: area=%s gameplay=%s ptr=%s ptr_area=%s a846=%s popup=%s frame=%s overlay=%s', key[0], key[1], '0x%04X' % fg_ptr if fg_ptr is not None else 'n/a', key[2], '0x%04X' % a846 if a846 is not None else 'n/a', popup if popup is not None else 'n/a', '0x%02X' % frame if frame is not None else 'n/a', key[6])

def reset_text_window_probe(w) -> None:
    w._text_window_probe_key = None
    w._text_window_unpointed_since = None
    w._text_window_unpointed_logged = False
__all__ = ['note_text_window_signals', 'reset_text_window_probe']
