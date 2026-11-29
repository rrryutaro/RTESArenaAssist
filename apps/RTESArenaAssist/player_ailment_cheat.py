from __future__ import annotations
from typing import Optional
OFF_STATUS_FLAGS = 1457
OFF_STATUS_COUNTERS = 1459
DISEASE_FLAG = 1
DISEASE_COUNTER_INDEX = 0
DISEASE_COUNTER_VALUE = 1
OFF_BUFFS = 1632
BUFF_SIZE = 60
BUFF_COUNT = 16
BUFF_OFF_PLAYER_PTR = 40
BUFF_OFF_INDEX = 58
BUFF_OFF_RELEASED = 59
BUFF_UNUSED = 255
DISEASE_INDEX_BASE = 10
DISEASE_COUNT = 17
OFF_PLAYER_PTR_COPY = 3420
PLAYER_RECORD_OFFSET = 420
_NEW_DURATION = 1440
OK = 'ok'
NO_SLOT = 'no_slot'
NO_SEGMENT = 'no_segment'
READ_ERROR = 'read_error'
AILMENT_FLAGS = (2, 4, 32, 64, 512)
_AILMENT_MASK = 0
for _bit in AILMENT_FLAGS:
    _AILMENT_MASK |= _bit

def ailment_label(bit: int) -> str:
    import player_condition
    pos = player_condition.flag_window_position(bit)
    return player_condition.window_word(pos) if pos is not None else ''

def healthy_label() -> str:
    import player_condition
    return player_condition.window_word(player_condition.HEALTHY_WORD)

def read_ailment_flags(analyzer, anchor: int) -> Optional[int]:
    head = _read(analyzer, anchor + OFF_STATUS_FLAGS, 2)
    if head is None:
        return None
    return (head[0] | head[1] << 8) & _AILMENT_MASK

def write_ailment_flags(analyzer, anchor: int, on_bits: int) -> str:
    head = _read(analyzer, anchor + OFF_STATUS_FLAGS, 2)
    if head is None:
        return READ_ERROR
    flags = (head[0] | head[1] << 8) & ~_AILMENT_MASK | on_bits & _AILMENT_MASK
    analyzer.write_bytes(anchor + OFF_STATUS_FLAGS, bytes([flags & 255, flags >> 8 & 255]))
    return OK

def disease_name_keys() -> tuple:
    return tuple(('status_buffer_text.disease.%d' % i for i in range(DISEASE_COUNT)))

def _is_disease_index(v: int) -> bool:
    return DISEASE_INDEX_BASE <= v < DISEASE_INDEX_BASE + DISEASE_COUNT

def _read(analyzer, addr: int, size: int) -> Optional[bytes]:
    try:
        raw = analyzer.read_bytes(addr, size)
    except (OSError, AttributeError):
        return None
    if not raw or len(raw) < size:
        return None
    return bytes(raw)

def disease_slots(buffs: bytes) -> list:
    return [i for i in range(BUFF_COUNT) if _is_disease_index(buffs[i * BUFF_SIZE + BUFF_OFF_INDEX])]

def read_disease(analyzer, anchor: int) -> Optional[int]:
    buffs = _read(analyzer, anchor + OFF_BUFFS, BUFF_SIZE * BUFF_COUNT)
    if buffs is None:
        return None
    held = disease_slots(buffs)
    if not held:
        return -1
    return buffs[held[0] * BUFF_SIZE + BUFF_OFF_INDEX] - DISEASE_INDEX_BASE

def free_slot(buffs: bytes) -> Optional[int]:
    for i in range(BUFF_COUNT):
        if buffs[i * BUFF_SIZE + BUFF_OFF_INDEX] == BUFF_UNUSED:
            return i
    return None

def new_disease_buff(disease: int, player_ptr: bytes) -> bytes:
    rec = bytearray(BUFF_SIZE)
    for off in (0, 2, 4):
        rec[off] = _NEW_DURATION & 255
        rec[off + 1] = _NEW_DURATION >> 8
    rec[BUFF_OFF_PLAYER_PTR:BUFF_OFF_PLAYER_PTR + 4] = player_ptr
    rec[BUFF_OFF_INDEX] = DISEASE_INDEX_BASE + disease
    rec[BUFF_OFF_RELEASED] = 0
    return bytes(rec)

def _player_ptr(analyzer, anchor: int, buffs: bytes) -> Optional[bytes]:
    copy = _read(analyzer, anchor + OFF_PLAYER_PTR_COPY, 4)
    if copy is not None and copy[0] | copy[1] << 8 == PLAYER_RECORD_OFFSET and copy[2] | copy[3]:
        return copy
    for i in range(BUFF_COUNT):
        rec = buffs[i * BUFF_SIZE:(i + 1) * BUFF_SIZE]
        if rec[BUFF_OFF_INDEX] == BUFF_UNUSED:
            continue
        ptr = rec[BUFF_OFF_PLAYER_PTR:BUFF_OFF_PLAYER_PTR + 4]
        if ptr[0] | ptr[1] << 8 == PLAYER_RECORD_OFFSET and ptr[2] | ptr[3]:
            return bytes(ptr)
    return None

def _write_status(analyzer, anchor: int, on: bool) -> bool:
    head = _read(analyzer, anchor + OFF_STATUS_FLAGS, 2 + DISEASE_COUNTER_INDEX + 1)
    if head is None:
        return False
    flags = head[0] | head[1] << 8
    flags = flags | DISEASE_FLAG if on else flags & ~DISEASE_FLAG
    analyzer.write_bytes(anchor + OFF_STATUS_FLAGS, bytes([flags & 255, flags >> 8 & 255]))
    analyzer.write_bytes(anchor + OFF_STATUS_COUNTERS + DISEASE_COUNTER_INDEX, bytes([DISEASE_COUNTER_VALUE if on else 0]))
    return True

def apply_disease(analyzer, anchor: int, disease: int) -> str:
    if not 0 <= disease < DISEASE_COUNT:
        raise ValueError(disease)
    buffs = _read(analyzer, anchor + OFF_BUFFS, BUFF_SIZE * BUFF_COUNT)
    if buffs is None:
        return READ_ERROR
    held = disease_slots(buffs)
    if held:
        slot = held[0]
        analyzer.write_bytes(anchor + OFF_BUFFS + slot * BUFF_SIZE + BUFF_OFF_INDEX, bytes([DISEASE_INDEX_BASE + disease]))
    else:
        slot = free_slot(buffs)
        if slot is None:
            return NO_SLOT
        ptr = _player_ptr(analyzer, anchor, buffs)
        if ptr is None:
            return NO_SEGMENT
        analyzer.write_bytes(anchor + OFF_BUFFS + slot * BUFF_SIZE, new_disease_buff(disease, ptr))
    if not _write_status(analyzer, anchor, True):
        return READ_ERROR
    return OK

def clear_disease(analyzer, anchor: int) -> str:
    buffs = _read(analyzer, anchor + OFF_BUFFS, BUFF_SIZE * BUFF_COUNT)
    if buffs is None:
        return READ_ERROR
    empty = bytes(BUFF_OFF_INDEX) + bytes([BUFF_UNUSED, BUFF_UNUSED])
    for slot in disease_slots(buffs):
        analyzer.write_bytes(anchor + OFF_BUFFS + slot * BUFF_SIZE, empty)
    if not _write_status(analyzer, anchor, False):
        return READ_ERROR
    return OK
__all__ = ['apply_disease', 'clear_disease', 'AILMENT_FLAGS', 'ailment_label', 'healthy_label', 'read_ailment_flags', 'read_disease', 'write_ailment_flags', 'disease_name_keys', 'disease_slots', 'free_slot', 'new_disease_buff', 'DISEASE_COUNT', 'OK', 'NO_SLOT', 'NO_SEGMENT', 'READ_ERROR']
