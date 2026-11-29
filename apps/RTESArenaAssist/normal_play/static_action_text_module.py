from __future__ import annotations
import logging
from arena_aexe import AKEY_ACD_OFFSETS, detect_image_base
from assist_log import recog as _recog
from display_intent import PASSIVE_PANEL_OWNERS
import i18n_helper as i18n
_log = logging.getLogger('RTESArenaAssist')
OWNER = 'static_action_text'
_AKEYS = ('A425.0', 'A426.0', 'A427.0', 'A214.0', 'A217.0', 'A406.0', 'A407.0')
_IDS = tuple((f'npc_dialog.{key}' for key in _AKEYS))
_KINDS = ((0, 1), (2,), (3,), (4,), (5,), (6,))
_ALLOWED_OWNERS = ('', OWNER) + tuple(sorted(PASSIVE_PANEL_OWNERS))

def _read_records(w) -> tuple[str, ...]:
    anchor = getattr(w, '_anchor', None)
    if getattr(w, '_static_action_records_anchor', None) == anchor:
        return getattr(w, '_static_action_records', ('',) * len(_AKEYS))
    w._static_action_records_anchor = anchor
    out: list[str] = []
    try:
        detected = detect_image_base(w._analyzer, anchor)
        if not detected or detected[0] != 'ACD.EXE':
            raise ValueError('unsupported Arena executable')
        image_base = detected[1]
        for key in _AKEYS:
            raw = w._analyzer.read_bytes(image_base + AKEY_ACD_OFFSETS[key], 96)
            value = raw.split(b'\x00', 1)[0].decode('latin-1').strip()
            if not value or any((ord(ch) < 32 for ch in value)):
                raise ValueError(key)
            out.append(value)
    except (AttributeError, OSError, TypeError, UnicodeDecodeError, ValueError):
        out = [''] * len(_AKEYS)
    records = tuple(out)
    w._static_action_records = records
    return records

def _drawn_kind(w, band) -> int | None:
    if band.seen is not True:
        return getattr(w, '_static_action_shown_kind', None)
    records = _read_records(w)
    if len(records) != len(_AKEYS) or not all(records):
        w._static_action_shown_kind = None
        return None
    hits = tuple((band.drawn_line([text]) == 0 for text in records))
    drawn = [k for k, indices in enumerate(_KINDS) if any((hits[index] for index in indices))]
    kind = drawn[0] if len(drawn) == 1 else None
    w._static_action_shown_kind = kind
    return kind

def _payload(w, kind: int) -> tuple[str, str]:
    records = _read_records(w)
    indices = _KINDS[kind]
    original = '\n'.join((records[index] for index in indices))
    translated = '\n'.join((i18n.text_opt(_IDS[index]) or records[index] for index in indices))
    return (original, translated)

def poll_static_action_text(w, *, band, in_play: bool) -> None:
    if not in_play:
        release_static_action_text(w)
        return
    kind = _drawn_kind(w, band)
    event = (band.episode, kind) if kind is not None else None
    if event is not None and event != getattr(w, '_static_action_event', None):
        original, translated = _payload(w, kind)
        if w._ui_router.update_translation(OWNER, original, translated, speech_role='situation', speech_action='reannounce', allowed_current_owners=_ALLOWED_OWNERS, reason=OWNER):
            w._static_action_event = event
            w._static_action_spoken_seen = False
            w._static_action_open = True
            _recog(_log, '静的赤文字: 出す kind=%d episode=%d', kind, band.episode)
    _poll_lifetime(w, band)

def _poll_lifetime(w, band) -> None:
    if not getattr(w, '_static_action_open', False):
        return
    try:
        speaking_owner = w._translation_feed.speaking_owner()
    except AttributeError:
        speaking_owner = None
    try:
        speaking = bool(w._tts.is_speaking())
    except AttributeError:
        speaking = False
    if speaking_owner == OWNER and speaking:
        w._static_action_spoken_seen = True
        return
    if getattr(w, '_static_action_spoken_seen', False):
        w._static_action_spoken_seen = False
        w._static_action_open = False
        w._ui_router.clear_if_owner(OWNER)
        return
    if band.seen is True and getattr(w, '_static_action_shown_kind', None) is None:
        w._static_action_open = False
        w._ui_router.clear_if_owner(OWNER)

def release_static_action_text(w) -> None:
    w._static_action_shown_kind = None
    w._static_action_event = None
    w._static_action_spoken_seen = False
    w._static_action_open = False
    w._ui_router.clear_if_owner(OWNER)
__all__ = ['OWNER', 'poll_static_action_text', 'release_static_action_text']
