from __future__ import annotations
import re
from typing import NamedTuple, Optional

class TempleResponseCandidate(NamedTuple):
    text: str
    lookup_hit: bool
    source_offset: int
    raw_text: str = ''
_FMT_PREFIX_RE = re.compile('^([0-9]{3})([A-Za-z].*)$', re.S)
_HEAL_OFFER_CONTAM_RE = re.compile('Can I give you some of\\s+(.+?(?:is in perfect condition|thou art healed).*)$', re.S)
_HEALED_RESULT_RE = re.compile('^(?P<subject>.+?)(?P<suffix>,\\s*thou art healed.*)$', re.S)
_PERFECT_RESULT_RE = re.compile('^(?P<subject>.+?)(?P<suffix>\\s+is in perfect condition.*)$', re.S)

def _strip_heal_offer_prefix(text: str) -> str:
    s = text or ''
    if 'Can I give you some of' not in s:
        return s
    m = _HEAL_OFFER_CONTAM_RE.search(s)
    if m:
        return ' '.join(m.group(1).split())
    return s
_PLAYER_NAME_OFFSET = 429
_PLAYER_NAME_LEN = 26

def read_player_first_name(analyzer, anchor: int) -> str:
    try:
        raw = analyzer.read_bytes(anchor + _PLAYER_NAME_OFFSET, _PLAYER_NAME_LEN)
    except (OSError, AttributeError, TypeError):
        return ''
    if not raw:
        return ''
    try:
        name = raw.split(b'\x00', 1)[0].decode('ascii', errors='replace').strip()
    except Exception:
        return ''
    return name.split()[0] if name else ''

def _last_subject_token(prefix: str) -> str:
    tokens = re.findall("[A-Za-z][A-Za-z0-9'_-]*", prefix or '')
    if not tokens:
        return ''
    token = tokens[-1]
    if token[:1].islower():
        for idx, ch in enumerate(token):
            if ch.isupper():
                return token[idx:]
    return token

def _repair_result_subject_prefix(text: str, player_name: str='') -> str:
    s = text or ''
    for rx in (_HEALED_RESULT_RE, _PERFECT_RESULT_RE):
        m = rx.match(s)
        if not m:
            continue
        subject = ' '.join((m.group('subject') or '').split()).strip()
        if not subject:
            continue
        if player_name and subject != player_name and subject.endswith(player_name):
            return player_name + m.group('suffix')
        if not re.search('[\\s,.;:]', subject):
            return s
        repaired = _last_subject_token(subject)
        if repaired:
            return repaired + m.group('suffix')
    return s

def canonicalize_priest_text(text: str, prev_byte: Optional[int]=None, player_name: str='') -> str:
    s = text or ''
    m = _FMT_PREFIX_RE.match(s)
    if m:
        rest = m.group(2)
        if prev_byte == 9:
            s = rest
        elif is_temple_priest_text(rest):
            s = rest
    return _repair_result_subject_prefix(_strip_heal_offer_prefix(s), player_name)

class TempleResponseRead(NamedTuple):
    candidates: list
    current_ptr: int | None
_RESPONSE_REGIONS: tuple[tuple[int, int], ...] = ((37534, 512), (4160, 512))
_MIN_RESPONSE_LEN = 5
_CURRENT_TEXT_PTR_OFFSET = 43076
TEMPLE_MENU_PTR_LO = 29279
TEMPLE_MENU_PTR_HI = 30303
_POPUP_GATE_OFFSET = 36724
_GATE_POPUP_OPEN = 0
NO_MONEY_TEXT_OFFSET = 6540
NO_MONEY_TEXT_PREFIX = "You don't have enough money"
_TEXT_END_SCAN_LEN = 512

def _read_text_cursors(analyzer, anchor: int) -> tuple:
    from active_template_reader import TEXT_CURSOR_SLOT_OFFSETS
    vals = []
    for off in TEXT_CURSOR_SLOT_OFFSETS:
        try:
            raw = analyzer.read_bytes(anchor + off, 2)
        except (OSError, AttributeError):
            return ()
        if not raw or len(raw) < 2:
            return ()
        vals.append(raw[0] | raw[1] << 8)
    return tuple(vals)

def read_text_cursors(analyzer, anchor: int) -> tuple:
    return _read_text_cursors(analyzer, anchor)

def text_is_last_drawn(analyzer, anchor: int, text_offset: int) -> bool:
    try:
        raw = analyzer.read_bytes(anchor + text_offset, _TEXT_END_SCAN_LEN)
    except (OSError, AttributeError):
        return False
    if not raw:
        return False
    end = raw.find(b'\x00')
    if end <= 0:
        return False
    return text_offset + end + 1 in _read_text_cursors(analyzer, anchor)

def read_no_money_candidate(analyzer, anchor: int):
    try:
        raw = analyzer.read_bytes(anchor + NO_MONEY_TEXT_OFFSET, 64)
    except (OSError, AttributeError):
        return None
    if not raw:
        return None
    end = raw.find(b'\x00')
    if end <= 0:
        return None
    try:
        text = raw[:end].decode('ascii')
    except UnicodeDecodeError:
        return None
    if not text.startswith(NO_MONEY_TEXT_PREFIX):
        return None
    if not text_is_last_drawn(analyzer, anchor, NO_MONEY_TEXT_OFFSET):
        return None
    return TempleResponseCandidate(text=text, lookup_hit=True, source_offset=NO_MONEY_TEXT_OFFSET, raw_text=text)

def read_popup_gate(analyzer, anchor: int) -> int | None:
    try:
        raw = analyzer.read_bytes(anchor + _POPUP_GATE_OFFSET, 1)
    except (OSError, AttributeError):
        return None
    if not raw:
        return None
    return raw[0]

def gate_menu_foreground(gate: int | None) -> bool:
    return gate is not None and gate != _GATE_POPUP_OPEN

def gate_popup_open(gate: int | None) -> bool:
    return gate == _GATE_POPUP_OPEN
_GATE_HYSTERESIS_POLLS = 2

def temple_gate_foreground(w, analyzer, anchor: int) -> tuple[bool, bool, int]:
    gate = read_popup_gate(analyzer, anchor)
    prev_val = getattr(w, '_temple_gate_stable_value', None)
    prev_cnt = int(getattr(w, '_temple_gate_stable_count', 0) or 0)
    if gate == prev_val:
        cnt = prev_cnt + 1
    else:
        cnt = 1
    w._temple_gate_stable_value = gate
    w._temple_gate_stable_count = cnt
    stable = cnt >= _GATE_HYSTERESIS_POLLS
    menu_fg = bool(stable and gate_menu_foreground(gate))
    popup_fg = bool(stable and gate == _GATE_POPUP_OPEN)
    return (menu_fg, popup_fg, gate if gate is not None else -1)
_PHASE_NPC_OFFSET = 43077
_PHASE_AUX_OFFSET = 43079
_PHASE_MODE_OFFSET = 43085
_PHASE_SELECT_OFFSET = 43067
_PHASE_ACTIVE_VALUE = 117
_RESULT_VIEW_PTR_OFFSET = 36718
_RESULT_INTENT_HINT_OFFSET = 44470
_BLESS_RESULT_INTENT_VALUE = 119
_BLESS_RESULT_VIEW_LO_BYTES = frozenset({89, 90})
_LEGACY_BLESS_RESULT_PTR = 7514

class TempleViewState(NamedTuple):
    kind: str
    phase: str
    values: dict

def _read_u8(analyzer, anchor: int, off: int) -> int | None:
    try:
        b = analyzer.read_bytes(anchor + off, 1)
        return b[0] if b else None
    except (OSError, AttributeError):
        return None

def _read_u16(analyzer, anchor: int, off: int) -> int | None:
    try:
        b = analyzer.read_bytes(anchor + off, 2)
    except (OSError, AttributeError):
        return None
    if not b or len(b) < 2:
        return None
    return b[0] | b[1] << 8

def classify_temple_view(analyzer, anchor: int) -> TempleViewState:
    gate = _read_u8(analyzer, anchor, _POPUP_GATE_OFFSET)
    npc = _read_u8(analyzer, anchor, _PHASE_NPC_OFFSET)
    sel = _read_u8(analyzer, anchor, _PHASE_SELECT_OFFSET)
    aux = _read_u8(analyzer, anchor, _PHASE_AUX_OFFSET)
    mode = _read_u8(analyzer, anchor, _PHASE_MODE_OFFSET)
    result_ptr = _read_u16(analyzer, anchor, _RESULT_VIEW_PTR_OFFSET)
    intent = _read_u8(analyzer, anchor, _RESULT_INTENT_HINT_OFFSET)
    result_lo = result_ptr & 255 if isinstance(result_ptr, int) else None
    values = {'gate': gate, 'npc': npc, 'sel': sel, 'aux': aux, 'mode': mode, 'result_ptr': result_ptr, 'result_lo': result_lo, 'intent': intent}
    if gate_menu_foreground(gate):
        return TempleViewState('menu', 'menu', values)
    if sel == _PHASE_ACTIVE_VALUE and npc == 0 and (aux == 0) and (result_ptr == _LEGACY_BLESS_RESULT_PTR or (intent == _BLESS_RESULT_INTENT_VALUE and result_lo in _BLESS_RESULT_VIEW_LO_BYTES)):
        return TempleViewState('donation_blessing', 'select_input', values)
    if sel == _PHASE_ACTIVE_VALUE:
        return TempleViewState('select_input', 'select_input', values)
    if npc == _PHASE_ACTIVE_VALUE:
        return TempleViewState('service_result', 'result', values)
    return TempleViewState('out', 'out', values)
_RESULT_EDGE_OFFSETS = (36732, 36734, 36754, 36756)

def classify_temple_phase(analyzer, anchor: int) -> tuple[str, dict]:
    view = classify_temple_view(analyzer, anchor)
    return (view.phase, view.values)

def read_temple_result_edge_signature(analyzer, anchor: int) -> tuple[int, ...] | None:
    try:
        vals = []
        for off in _RESULT_EDGE_OFFSETS:
            b = analyzer.read_bytes(anchor + off, 1)
            if not b:
                return None
            vals.append(b[0])
        return tuple(vals)
    except (OSError, AttributeError):
        return None

def is_temple_priest_text(text: str) -> bool:
    s = ' '.join((text or '').split())
    if not s:
        return False
    if s.startswith('Receive our blessings'):
        return True
    if 'thou art healed' in s:
        return True
    if 'is in perfect condition' in s:
        return True
    if s.startswith('How much do you wish to donate?'):
        return True
    if s.startswith('Curing '):
        return True
    if s.startswith('We humbly beg your forgivness'):
        return True
    if s.startswith('This service will cost'):
        return True
    if s.startswith("Can't you afford it"):
        return True
    if s.startswith(NO_MONEY_TEXT_PREFIX):
        return True
    return False

def is_transient_priest_text(text: str) -> bool:
    return ' '.join((text or '').split()).startswith('Curing ')

def lookup_temple_priest_text(text: str):
    if not is_temple_priest_text(text):
        return None
    try:
        import npc_dialog_lookup as ndl
    except ImportError:
        return None
    try:
        return ndl.lookup(text)
    except Exception:
        return None

def format_temple_priest_text(text: str) -> str | None:
    try:
        import npc_dialog_lookup as ndl
    except ImportError:
        return None
    result = lookup_temple_priest_text(text)
    if result is None:
        return None
    ja_tmpl, placeholders = result
    try:
        return ndl.format_japanese(ja_tmpl, placeholders)
    except Exception:
        return None

def read_current_text_pointer(analyzer, anchor: int) -> int | None:
    try:
        raw = analyzer.read_bytes(anchor + _CURRENT_TEXT_PTR_OFFSET, 2)
    except (OSError, AttributeError):
        return None
    if not raw or len(raw) < 2:
        return None
    return raw[0] | raw[1] << 8

def pointer_in_menu_group(ptr: int | None) -> bool:
    return ptr is not None and TEMPLE_MENU_PTR_LO <= ptr <= TEMPLE_MENU_PTR_HI

def _scan_runs(analyzer, anchor: int) -> list[tuple[int, str, Optional[int]]]:
    out: list[tuple[int, str, Optional[int]]] = []
    for base, length in _RESPONSE_REGIONS:
        try:
            raw = analyzer.read_bytes(anchor + base, length)
        except (OSError, AttributeError):
            continue
        if not raw:
            continue
        out.extend(_runs_of(raw, base))
    return out

def _runs_of(raw: bytes, base: int) -> list[tuple[int, str, Optional[int]]]:
    out: list[tuple[int, str, Optional[int]]] = []
    n = len(raw)
    i = 0
    while i < n:
        if not 32 <= raw[i] <= 126:
            i += 1
            continue
        j = i
        while j < n and 32 <= raw[j] <= 126:
            j += 1
        text = raw[i:j].decode('ascii', errors='replace').strip()
        if len(text) >= _MIN_RESPONSE_LEN:
            prev_b = raw[i - 1] if i > 0 else None
            out.append((base + i, text, prev_b))
        i = j + 1
    return out

def _join_line_breaks(analyzer, anchor: int) -> list[tuple[int, str, Optional[int], tuple]]:
    out = []
    for base, length in _RESPONSE_REGIONS:
        try:
            raw = analyzer.read_bytes(anchor + base, length)
        except (OSError, AttributeError):
            continue
        if not raw:
            continue
        runs = _runs_of(raw, base)
        k = 0
        while k < len(runs):
            group = [runs[k]]
            while k + 1 < len(runs):
                off, _text, _pb = group[-1]
                end = off - base
                while end < len(raw) and 32 <= raw[end] <= 126:
                    end += 1
                nxt = runs[k + 1]
                if end < len(raw) and raw[end] == 13 and (nxt[0] - base == end + 1):
                    group.append(nxt)
                    k += 1
                else:
                    break
            if len(group) > 1:
                joined = ' '.join(' '.join((t for _o, t, _p in group)).split())
                out.append((group[0][0], joined, group[0][2], tuple(group)))
            k += 1
    return out

def read_temple_response_candidates(analyzer, anchor: int) -> TempleResponseRead:
    try:
        import npc_dialog_lookup as ndl
    except ImportError:
        ndl = None
    candidates: list[TempleResponseCandidate] = []
    seen: set[tuple[int, str]] = set()
    player_name = read_player_first_name(analyzer, anchor)

    def _hit(canon: str) -> bool:
        if ndl is None:
            return False
        try:
            return ndl.lookup(canon) is not None
        except Exception:
            return False
    runs = _scan_runs(analyzer, anchor)
    covered: set[int] = set()
    joined_first: dict[int, tuple[str, Optional[int]]] = {}
    for off, joined, prev_b, group in _join_line_breaks(analyzer, anchor):
        canon = canonicalize_priest_text(joined, prev_b, player_name)
        if is_temple_priest_text(canon) and _hit(canon):
            joined_first[off] = (joined, prev_b)
            covered.update((o for o, _t, _p in group))
    for off, raw_text, prev_b in runs:
        if off in joined_first:
            raw_text, prev_b = joined_first[off]
        elif off in covered:
            continue
        canon = canonicalize_priest_text(raw_text, prev_b, player_name)
        if not is_temple_priest_text(canon):
            continue
        key = (off, canon)
        if key in seen:
            continue
        seen.add(key)
        if not _hit(canon):
            continue
        candidates.append(TempleResponseCandidate(text=canon, lookup_hit=True, source_offset=off, raw_text=raw_text))
    try:
        current_ptr = read_current_text_pointer(analyzer, anchor)
    except Exception:
        current_ptr = None
    return TempleResponseRead(candidates, current_ptr)

def has_temple_response_surface(analyzer, anchor: int) -> bool:
    read = read_temple_response_candidates(analyzer, anchor)
    return bool(read.candidates)
__all__ = ['TempleResponseCandidate', 'TempleResponseRead', 'TempleViewState', 'canonicalize_priest_text', 'classify_temple_phase', 'classify_temple_view', 'temple_gate_foreground', 'format_temple_priest_text', 'gate_menu_foreground', 'gate_popup_open', 'has_temple_response_surface', 'is_temple_priest_text', 'is_transient_priest_text', 'lookup_temple_priest_text', 'pointer_in_menu_group', 'read_current_text_pointer', 'read_player_first_name', 'read_popup_gate', 'read_temple_result_edge_signature', 'read_temple_response_candidates']
