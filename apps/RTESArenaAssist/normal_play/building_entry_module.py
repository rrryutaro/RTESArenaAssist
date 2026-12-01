from __future__ import annotations
import logging
from display_intent import PASSIVE_PANEL_OWNERS
from screen_img_signals import ENTRY_CIF_IMGS, ENTRY_DIALOG_MENU_IMGS, ENTRY_NON_XMI_IMGS
_log = logging.getLogger('RTESArenaAssist')
_MAX_DIAG_DUMPS = 6
_DIALOG_MENU_IMGS = ENTRY_DIALOG_MENU_IMGS
_NON_ENTRY_XMI_IMGS = ENTRY_NON_XMI_IMGS
_ENTRY_CIF_IMGS = ENTRY_CIF_IMGS
OWNER = 'building_entry'

def entry_message_open(family_is_entry: bool, text_shown: bool) -> bool:
    return bool(family_is_entry) and bool(text_shown)

def begin_entry_episode(w) -> None:
    w._building_entry_pending = True
    w._building_entry_msg_buf_written = False
    w._b288_entry_diag_count = 0
    w._building_entry_push_key = None
    w._building_entry_delivered = False
    w._building_entry_log_key = None
    w._building_entry_text = ''

def end_entry_episode(w) -> None:
    w._building_entry_pending = False
    w._building_entry_msg_buf_written = False
    w._building_entry_push_key = None
    w._building_entry_delivered = False
    w._building_entry_log_key = None
    w._building_entry_text = ''

def note_msg_buf_written(w) -> None:
    if getattr(w, '_building_entry_pending', False):
        w._building_entry_msg_buf_written = True

def current_entry_text(w) -> str:
    return str(getattr(w, '_building_entry_text', '') or '')

def _push_entry(w, key: tuple, en: str, ja: str, *, speech_role: str | None) -> bool:
    if en:
        w._building_entry_text = en
    router = w._ui_router
    kwargs = {'speech_role': speech_role} if speech_role else {}
    if getattr(w, '_building_entry_push_key', None) != key:
        w._building_entry_push_key = key
        w._building_entry_delivered = False
        router.update_translation(OWNER, en, ja, **kwargs)
        return True
    if getattr(w, '_building_entry_delivered', False):
        return False
    applied = getattr(router, 'applied_owner', None)
    applied_owner = applied() if callable(applied) else ''
    if applied_owner == OWNER:
        w._building_entry_delivered = True
        return False
    if applied_owner == '' or applied_owner in PASSIVE_PANEL_OWNERS:
        router.update_translation(OWNER, en, ja, **kwargs)
        return True
    return False

def should_poll_building_entry(*, entry_phase: bool, displaying: bool, pending: bool, img_name: str) -> bool:
    img_upper = (img_name or '').upper()
    if img_upper in _NON_ENTRY_XMI_IMGS:
        return False
    entry_xmi_surface = img_upper.endswith('.XMI') and img_upper not in _DIALOG_MENU_IMGS
    entry_surface = entry_xmi_surface or img_upper in _ENTRY_CIF_IMGS
    if not entry_phase:
        return bool(pending and entry_surface)
    if displaying or pending:
        return True
    if img_upper in _DIALOG_MENU_IMGS:
        return False
    return entry_surface

def building_entry_active_for_poll(w, *, entry_phase: bool, pending: bool, img_name: str) -> bool:
    try:
        displaying = bool(w._ui_router.is_owner(OWNER))
    except AttributeError:
        displaying = False
    return should_poll_building_entry(entry_phase=entry_phase, displaying=displaying, pending=pending, img_name=img_name)

def _diag_dump_memory(w, msg_buf: str, npc_dialog: str) -> None:
    _dump_count = getattr(w, '_b288_entry_diag_count', 0)
    if _dump_count >= _MAX_DIAG_DUMPS:
        return
    w._b288_entry_diag_count = _dump_count + 1
    _log.warning('entry diag [%d/%d]: msg_buf=%r npc_dialog=%r', _dump_count + 1, _MAX_DIAG_DUMPS, msg_buf[:120] if msg_buf else '', npc_dialog[:120] if npc_dialog else '')
    _diag_offsets = ((4164, 512, '0x1044 npc_dialog'), (37534, 512, '0x929E b131 buffer'), (39582, 512, '0x9A9E msg_buf'), (39034, 512, '0x987A negot_rendered'), (36864, 512, '0x9000+512'), (37888, 512, '0x9400+512'), (38400, 512, '0x9600+512'), (38912, 512, '0x9800+512'))
    for _off, _len, _label in _diag_offsets:
        try:
            _raw = w._analyzer.read_bytes(w._anchor + _off, _len)
            _chunks: list[str] = []
            _pos = 0
            while _pos < len(_raw) and len(_chunks) < 6:
                if _raw[_pos] == 0:
                    _pos += 1
                    continue
                _end = _pos
                while _end < len(_raw) and _raw[_end] != 0:
                    _end += 1
                _frag = _raw[_pos:_end].decode('ascii', errors='replace')
                _printable = sum((1 for c in _frag if 32 <= ord(c) <= 126))
                if _frag and _printable / len(_frag) >= 0.8 and (len(_frag.strip()) >= 4):
                    _chunks.append(_frag.strip()[:120])
                _pos = _end + 1
            if _chunks:
                _log.warning('entry diag [%d/%d] %s: %s', _dump_count + 1, _MAX_DIAG_DUMPS, _label, ' | '.join((f'{c!r}' for c in _chunks[:4])))
        except (OSError, AttributeError) as _exc:
            _log.debug('entry diag %s read failed: %s', _label, _exc)

def _read_b131_buffer(w) -> str:
    try:
        _raw = w._analyzer.read_bytes(w._anchor + 37534, 256)
        _end = _raw.find(b'\x00')
        if _end == -1:
            _end = len(_raw)
        _text = _raw[:_end].decode('ascii', errors='replace').strip()
        return _text if _text else ''
    except (OSError, AttributeError):
        return ''

def _read_b131_chunks(w) -> list[str]:
    try:
        raw = w._analyzer.read_bytes(w._anchor + 37534, 512)
    except (OSError, AttributeError):
        return []
    chunks: list[str] = []
    pos = 0
    while pos < len(raw):
        while pos < len(raw) and raw[pos] == 0:
            pos += 1
        if pos >= len(raw):
            break
        end = pos
        while end < len(raw) and raw[end] != 0:
            end += 1
        frag = raw[pos:end].decode('ascii', errors='replace').strip()
        printable = sum((1 for c in frag if 32 <= ord(c) <= 126))
        if frag and printable / max(len(frag), 1) >= 0.8:
            chunks.append(frag)
        pos = end + 1
    return chunks

def _normalize_for_lookup(text: str) -> str:
    import re
    return re.sub('\\s+', ' ', text.replace('\n', ' ').replace('\r', ' '))

def _read_msg_buf_chunks(w) -> list[str]:
    try:
        raw = w._analyzer.read_bytes(w._anchor + 39582, 512)
    except (OSError, AttributeError):
        return []
    chunks: list[str] = []
    for seg in raw.split(b'\x00'):
        frag = seg.decode('ascii', errors='replace').strip()
        printable = sum((1 for c in frag if 32 <= ord(c) <= 126))
        if frag and printable / max(len(frag), 1) >= 0.8 and (len(frag) >= 2):
            chunks.append(frag)
        elif chunks:
            break
    return chunks

def _join_candidates(base: str, suffix: str) -> list[str]:
    forms = [f'{base} {suffix}'.strip(), f'{base}{suffix}'.strip()]
    for k in range(min(len(base), len(suffix) - 1), 0, -1):
        if base.endswith(suffix[:k]):
            merged = f'{base[:-k]}{suffix}'.strip()
            if merged not in forms:
                forms.append(merged)
            break
    return forms

def _build_entry_text_candidates(w, msg_buf: str) -> list[str]:
    if not msg_buf:
        return []
    _normalized_msg = _normalize_for_lookup(msg_buf).strip()
    candidates = [_normalized_msg]
    if _normalized_msg.endswith(('.', '?', '!')):
        return candidates
    chunks_all = [_normalize_for_lookup(chunk).strip() for chunk in _read_b131_chunks(w) if chunk.strip()]
    if not chunks_all:
        return candidates
    msg_chunks = _read_msg_buf_chunks(w)
    full_msg = _normalize_for_lookup(' '.join(msg_chunks)).strip() if len(msg_chunks) > 1 else ''
    chunks = [chunk for chunk in chunks_all if chunk not in _normalized_msg and (not full_msg or chunk not in full_msg)]
    if not chunks:
        return candidates
    variants = []
    variants.append(' '.join(chunks))
    if len(chunks) > 1:
        variants.append(' '.join(reversed(chunks)))
    for suffix in variants:
        if not suffix or suffix in _normalized_msg:
            continue
        for candidate in _join_candidates(_normalized_msg, suffix):
            if candidate not in candidates:
                candidates.append(candidate)
    if full_msg:
        bodies = [full_msg]
        for suffix in variants:
            if not suffix or suffix in full_msg:
                continue
            bodies.extend(_join_candidates(full_msg, suffix))
        for cand in bodies:
            if cand and cand not in candidates:
                candidates.append(cand)
    return candidates

def _build_full_entry_text(w, msg_buf: str) -> str:
    candidates = _build_entry_text_candidates(w, msg_buf)
    return candidates[0] if candidates else ''

def _entry_original_allowed(*, pending: bool, msg_buf_written: bool) -> bool:
    return bool(pending and msg_buf_written)

def _push_entry_original(w, msg_buf: str) -> bool:
    _en = _normalize_for_lookup(msg_buf).strip() if msg_buf else ''
    if not _en:
        return False
    _entry_key = ('original_fallback', None, _en[:40])
    _push_entry(w, _entry_key, _en, '', speech_role=None)
    if getattr(w, '_building_entry_log_key', None) != _entry_key:
        w._building_entry_log_key = _entry_key
        _log.info('panel_owner -> building_entry (src=original_fallback en=%r)', _en[:40])
    return True

def poll_building_entry(w, *, building_entry_active: bool, entry_phase_prev: bool, msg_buf: str, npc_dialog: str) -> bool:
    entry_handled = False
    if building_entry_active:
        try:
            from template_dat_building_lookup import lookup as _bld_lookup
            _full_texts = _build_entry_text_candidates(w, msg_buf)
            _entry_candidates = [*[(f'msg_buf_full[{idx}]', txt) for idx, txt in enumerate(_full_texts)], ('msg_buf', msg_buf), ('b131', _read_b131_buffer(w)), ('npc_dialog', npc_dialog)]
            for _src, _txt in _entry_candidates:
                if not _txt:
                    continue
                _entry_result = _bld_lookup(_txt)
                if _entry_result is None:
                    continue
                _entry_ja, _entry_meta = _entry_result
                _entry_key = (_src, _entry_meta.get('matched_key'), _txt[:40])
                _push_entry(w, _entry_key, _txt, _entry_ja, speech_role='situation')
                if getattr(w, '_building_entry_log_key', None) != _entry_key:
                    w._building_entry_log_key = _entry_key
                    _log.info('panel_owner -> building_entry (src=%s key=%s en=%r)', _src, _entry_meta.get('matched_key'), _txt[:40])
                try:
                    from normal_play.copy_selector_observation import observe as _observe_copy
                    _observe_copy(w, _entry_meta, _txt, src=_src)
                except Exception:
                    pass
                w._building_entry_pending = False
                w._building_entry_msg_buf_written = False
                entry_handled = True
                break
        except Exception:
            _log.exception('building entry lookup failed')
        if not entry_handled:
            _diag_dump_memory(w, msg_buf, npc_dialog)
            if _entry_original_allowed(pending=getattr(w, '_building_entry_pending', False), msg_buf_written=getattr(w, '_building_entry_msg_buf_written', False)):
                entry_handled = _push_entry_original(w, msg_buf)
    elif entry_phase_prev or getattr(w, '_building_entry_pending', False):
        _pushed = getattr(w, '_building_entry_push_key', None) is not None
        end_entry_episode(w)
        if _pushed:
            w._ui_router.notify_display_unit_closed(OWNER)
        if w._ui_router.clear_if_owner(OWNER, notify_close=False):
            _log.info("panel_owner -> '' (entry message closed)")
    return entry_handled
__all__ = ['OWNER', 'entry_message_open', 'begin_entry_episode', 'end_entry_episode', 'note_msg_buf_written', 'building_entry_active_for_poll', 'poll_building_entry', 'should_poll_building_entry']
