from __future__ import annotations
import logging
from typing import Optional
_log = logging.getLogger('RTESArenaAssist')
KEY_RING_OFFSET = 1618
KEY_SLOT_COUNT = 12
KEY_TYPE_COUNT = 12
EMPTY_SLOT = 197
DISPLAY_MAP = 'map'
DISPLAY_OVERLAY_TOP = 'overlay_top'
DISPLAY_OVERLAY_SIDE = 'overlay_side'
DISPLAY_MODES = (DISPLAY_MAP, DISPLAY_OVERLAY_TOP, DISPLAY_OVERLAY_SIDE)
ORIENTATION_VERTICAL = 'vertical'
ORIENTATION_HORIZONTAL = 'horizontal'
ORIENTATIONS = (ORIENTATION_VERTICAL, ORIENTATION_HORIZONTAL)

def decode_key_ring(raw) -> Optional[tuple[int, ...]]:
    if not isinstance(raw, (bytes, bytearray)) or len(raw) < KEY_SLOT_COUNT:
        return None
    keys: list[int] = []
    for value in raw[:KEY_SLOT_COUNT]:
        if value == EMPTY_SLOT:
            continue
        if not 1 <= value < EMPTY_SLOT:
            return None
        keys.append((value - 1) % KEY_TYPE_COUNT)
    return tuple(keys)

def read_door_keys(analyzer, anchor) -> Optional[tuple[int, ...]]:
    try:
        raw = analyzer.read_bytes(anchor + KEY_RING_OFFSET, KEY_SLOT_COUNT)
    except (OSError, AttributeError, TypeError):
        return None
    return decode_key_ring(raw)

def display_mode(settings_get) -> str:
    value = str(settings_get('door_key_display', DISPLAY_MAP))
    return value if value in DISPLAY_MODES else DISPLAY_MAP

def map_orientation(settings_get) -> str:
    value = str(settings_get('door_key_map_orientation', ORIENTATION_VERTICAL))
    return value if value in ORIENTATIONS else ORIENTATION_VERTICAL
NO_OVERLAY_KEYS = (None, ())

def overlay_keys(mode: str, keys) -> tuple:
    if mode not in (DISPLAY_OVERLAY_TOP, DISPLAY_OVERLAY_SIDE):
        return NO_OVERLAY_KEYS
    return (mode, tuple(keys))
_KEY_PICTURES = None

def key_images() -> dict:
    global _KEY_PICTURES
    if _KEY_PICTURES is not None:
        return _KEY_PICTURES
    images: dict = {}
    try:
        from PySide6.QtGui import QImage
        import cif_decoder
        from runtime_paths import install_vfs
        vfs = install_vfs()
        cif = vfs.read('KEYS.CIF') if vfs is not None else None
        pal = vfs.read('PAL.COL') if vfs is not None else None
        if cif and pal:
            palette = cif_decoder.load_col_bytes(pal)
            frames = cif_decoder.decode_cif_frames_bytes(cif)
            for index, (width, height, pixels) in enumerate(frames[:KEY_TYPE_COUNT]):
                rgba = bytearray(width * height * 4)
                for i, p in enumerate(pixels):
                    r, g, b = palette[p] if p < len(palette) else (0, 0, 0)
                    rgba[i * 4:i * 4 + 4] = bytes((r, g, b, 0 if p == 0 else 255))
                images[index] = QImage(bytes(rgba), width, height, width * 4, QImage.Format.Format_RGBA8888).copy()
    except Exception:
        _log.debug('door key images unavailable', exc_info=True)
        images = {}
    if images:
        _KEY_PICTURES = images
    return images
__all__ = ['KEY_RING_OFFSET', 'EMPTY_SLOT', 'DISPLAY_MAP', 'DISPLAY_OVERLAY_TOP', 'DISPLAY_OVERLAY_SIDE', 'DISPLAY_MODES', 'ORIENTATION_VERTICAL', 'ORIENTATION_HORIZONTAL', 'ORIENTATIONS', 'decode_key_ring', 'read_door_keys', 'display_mode', 'map_orientation', 'overlay_keys', 'NO_OVERLAY_KEYS', 'key_images']
