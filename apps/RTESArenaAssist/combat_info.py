from __future__ import annotations
from collections import deque
from dataclasses import dataclass, field, replace
from typing import NamedTuple, Optional
from attribute_formulas import calc_max_stamina_256
from viewer_constants import RT_ANGLE_MASK as PLAYER_ANGLE_MASK, RT_ANGLE_NORTH_RAW as PLAYER_ANGLE_NORTH, RT_ANGLE_OFFSET as PLAYER_ANGLE_OFFSET, RT_COORD_X_OFFSET as PLAYER_X_OFFSET, RT_COORD_Z_OFFSET as PLAYER_Z_OFFSET
PLAYER_HP_OFFSET = 509
PLAYER_MAX_HP_OFFSET = 511
PLAYER_EXP_OFFSET = 1453
PLAYER_BLOCK_END = PLAYER_EXP_OFFSET + 4
PLAYER_NPC_DATA_OFFSET = 420
COMBAT_ACTOR_SOURCE_OFFSET = 5120
COMBAT_ACTOR_TARGET_OFFSET = 5122
ENEMY_BASE_OFFSET = 177856
ENEMY_COUNT = 8
ENEMY_STRIDE = 1054
_ARENA_UNITS_PER_TILE = 128
ENEMY_HP_OFFSET = 89
ENEMY_MAX_HP_OFFSET = 91
ENEMY_STAMINA_OFFSET = 93
ENEMY_SPELL_POINTS_OFFSET = 102
ENEMY_MAX_SPELL_POINTS_OFFSET = 104
ENEMY_CURRENT_ATTRIBUTES_OFFSET = 41
ENEMY_EXP_OFFSET = 1033
ENEMY_STATUS_OFFSET = 1037
ENEMY_DEAD_FLAG = 256
ENEMY_NAME_OFFSET = 9
ENEMY_NAME_SIZE = 32
SPRITE_BASE_OFFSET = 3159
SPRITE_STRIDE = 28
SPRITE_FLAT_OFFSET = 12
SPRITE_FRAME_OFFSET = 13
SPRITE_FLAGS_OFFSET = 15
SPRITE_DATA_OFFSET = 18
SPRITE_UNUSED_FLAG = 16384
ENEMY_ATTACK_FRAMES = frozenset((8, 9, 10, 11))

@dataclass(frozen=True)
class EnemySnapshot:
    slot: int
    identity: tuple[int, int, int, int]
    race_id: int
    class_id: int
    level: int
    name: str
    sprite_flat: int
    hp: int
    max_hp: int
    stamina: int
    max_stamina: int
    spell_points: int
    max_spell_points: int
    experience: int
    status_flags: int
    x: int
    y: int
    z: int
    sprite_flags: int
    sprite_frame: int = 0
    sprite_data: int = 0

    @property
    def dead(self) -> bool:
        return self.hp <= 0 or bool(self.status_flags & ENEMY_DEAD_FLAG)

@dataclass(frozen=True)
class CombatSnapshot:
    player_hp: int
    player_max_hp: int
    player_experience: int
    player_x: int
    player_z: int
    player_angle_deg: float
    enemies: tuple[EnemySnapshot, ...]
    actor_pair: Optional[tuple[int, int]] = None

@dataclass(frozen=True)
class CombatReadDiagnostics:
    status: str
    detail: str

@dataclass(frozen=True)
class CombatReadResult:
    snapshot: Optional[CombatSnapshot]
    diagnostics: CombatReadDiagnostics

@dataclass(frozen=True)
class CombatSource:
    slot: int
    identity: tuple[int, int, int, int]
    frame: int = field(default=-1, compare=False)

class PlayerHealthSample(NamedTuple):
    hp: int
    max_hp: int
    source: Optional[CombatSource]
    actor_pair: tuple[int, int]

def read_player_health_sample(analyzer, anchor: int) -> PlayerHealthSample:
    end = COMBAT_ACTOR_TARGET_OFFSET + 2
    raw = analyzer.read_bytes(anchor + PLAYER_HP_OFFSET, end - PLAYER_HP_OFFSET)
    if len(raw) != end - PLAYER_HP_OFFSET:
        raise OSError('short player HP/combat context read')
    hp = _u16(raw, 0)
    max_hp = _u16(raw, PLAYER_MAX_HP_OFFSET - PLAYER_HP_OFFSET)
    if not (0 <= hp <= max_hp <= 32767 and max_hp > 0):
        raise ValueError('invalid player HP sample')
    source_offset = _u16(raw, COMBAT_ACTOR_SOURCE_OFFSET - PLAYER_HP_OFFSET)
    target_offset = _u16(raw, COMBAT_ACTOR_TARGET_OFFSET - PLAYER_HP_OFFSET)
    pair = (source_offset, target_offset)
    if target_offset != PLAYER_NPC_DATA_OFFSET or source_offset >= ENEMY_COUNT * ENEMY_STRIDE or source_offset % ENEMY_STRIDE:
        return PlayerHealthSample(hp, max_hp, None, pair)
    slot = source_offset // ENEMY_STRIDE
    try:
        rec = analyzer.read_bytes(anchor + ENEMY_BASE_OFFSET + source_offset, ENEMY_MAX_HP_OFFSET + 2)
        sprite = analyzer.read_bytes(anchor + SPRITE_BASE_OFFSET + slot * SPRITE_STRIDE, SPRITE_STRIDE)
    except (OSError, RuntimeError):
        return PlayerHealthSample(hp, max_hp, None, pair)
    if len(rec) != ENEMY_MAX_HP_OFFSET + 2 or len(sprite) != SPRITE_STRIDE or _u16(sprite, SPRITE_DATA_OFFSET) != source_offset or _u16(sprite, SPRITE_FLAGS_OFFSET) & SPRITE_UNUSED_FLAG:
        return PlayerHealthSample(hp, max_hp, None, pair)
    level = rec[6]
    enemy_hp = _i16(rec, ENEMY_HP_OFFSET)
    enemy_max_hp = _u16(rec, ENEMY_MAX_HP_OFFSET)
    if not (1 <= level <= 100 and 1 <= enemy_max_hp <= 32767 and (enemy_hp <= enemy_max_hp)):
        return PlayerHealthSample(hp, max_hp, None, pair)
    source = CombatSource(slot, (_u32(rec, 0), rec[4], rec[5], enemy_max_hp), frame=sprite[SPRITE_FRAME_OFFSET])
    return PlayerHealthSample(hp, max_hp, source, pair)

@dataclass(frozen=True)
class PlayerDamageObservation:
    serial: int
    amount: int
    hp: int
    max_hp: int
    source: Optional[CombatSource] = None
    note: str = ''

class PlayerHealthObserver:

    def __init__(self) -> None:
        self._serial = 0
        self._effective_hp: Optional[int] = None
        self._max_hp: Optional[int] = None
        self._observations: deque[PlayerDamageObservation] = deque(maxlen=64)
        self._last_pair: Optional[tuple[int, int]] = None
        self._last_source: Optional[CombatSource] = None

    @property
    def latest_serial(self) -> int:
        return self._serial

    def reset(self) -> None:
        self._effective_hp = None
        self._max_hp = None
        self._observations.clear()
        self._last_pair = None
        self._last_source = None

    def _source_of_this_drop(self, source: Optional[CombatSource], actor_pair: Optional[tuple[int, int]]) -> tuple[Optional[CombatSource], str]:
        if source is None:
            return (None, 'no_pair_enemy')
        if actor_pair is not None and self._last_pair is not None and (actor_pair != self._last_pair):
            return (source, 'pair_written')
        last = self._last_source
        if source.frame in ENEMY_ATTACK_FRAMES:
            return (source, 'attack_frame')
        if last is not None and last.slot == source.slot and (last.identity == source.identity) and (last.frame in ENEMY_ATTACK_FRAMES):
            return (source, 'previous_attack_frame')
        return (None, 'stale_pair')

    def observe(self, hp: int, max_hp: int, *, effective_hp: Optional[int]=None, source: Optional[CombatSource]=None, actor_pair: Optional[tuple[int, int]]=None) -> None:
        hp = int(hp)
        max_hp = int(max_hp)
        after = hp if effective_hp is None else int(effective_hp)
        if not (0 <= hp <= max_hp <= 32767 and 0 <= after <= max_hp):
            self.reset()
            return
        if self._effective_hp is not None and self._max_hp == max_hp:
            if hp < self._effective_hp:
                adopted, reason = self._source_of_this_drop(source, actor_pair)
                last = self._last_source
                self._serial += 1
                self._observations.append(PlayerDamageObservation(serial=self._serial, amount=self._effective_hp - hp, hp=hp, max_hp=max_hp, source=adopted, note=f"pair={self._last_pair}->{actor_pair} slot={(source.slot if source is not None else '-')} frame={(last.frame if last is not None else '-')}->{(source.frame if source is not None else '-')} source={reason}"))
        self._effective_hp = after
        self._max_hp = max_hp
        self._last_pair = actor_pair
        self._last_source = source

    def observations_after(self, serial: int) -> tuple[PlayerDamageObservation, ...]:
        return tuple((observation for observation in self._observations if observation.serial > int(serial)))

@dataclass(frozen=True)
class CombatEvent:
    serial: int
    kind: str
    amount: int
    enemy: Optional[EnemySnapshot] = None
    player_hp: int = 0
    player_max_hp: int = 0
    experience_gain: int = 0
    unnamed_source: Optional[tuple[int, tuple[int, int, int, int]]] = None

@dataclass(frozen=True)
class CombatView:
    snapshot: CombatSnapshot
    events: tuple[CombatEvent, ...]
    history: tuple[CombatEvent, ...]
    target: Optional[EnemySnapshot]
    show_active: bool
    show_result: bool
    damage_dealt: int = 0
    damage_received: int = 0
    experience_gained: int = 0
    defeated: tuple[EnemySnapshot, ...] = ()
    known_enemies: tuple[EnemySnapshot, ...] = ()
    attack_diagnostics: tuple[str, ...] = ()
    unseen_defeats: tuple[tuple[int, tuple[int, int, int, int]], ...] = ()
    sight_note: str = ''

    @property
    def latest_event(self) -> Optional[CombatEvent]:
        return self.events[-1] if self.events else None

def _u16(raw: bytes, offset: int) -> int:
    return int.from_bytes(raw[offset:offset + 2], 'little', signed=False)

def _i16(raw: bytes, offset: int) -> int:
    return int.from_bytes(raw[offset:offset + 2], 'little', signed=True)

def _u32(raw: bytes, offset: int) -> int:
    return int.from_bytes(raw[offset:offset + 4], 'little', signed=False)

def _stamina_display_value(raw: int) -> int:
    return round((int(raw) >> 6) * 100 / 256)

def _enemy_record_name(raw: bytes) -> str:
    field = bytes(raw[ENEMY_NAME_OFFSET:ENEMY_NAME_OFFSET + ENEMY_NAME_SIZE])
    end = field.find(b'\x00')
    if end <= 0:
        return ''
    candidate = field[:end]
    if not all((32 <= value <= 126 for value in candidate)):
        return ''
    name = candidate.decode('ascii').strip()
    if len(name) < 2 or not any((char.isalpha() for char in name)) or (not all((char.isalpha() or char in " '-." for char in name))):
        return ''
    return name

def read_combat_snapshot_detailed(analyzer, anchor: int) -> CombatReadResult:
    if analyzer is None or not anchor:
        return CombatReadResult(None, CombatReadDiagnostics('detached', 'analyzer/anchor unavailable'))
    try:
        player = analyzer.read_bytes(anchor + PLAYER_HP_OFFSET, PLAYER_BLOCK_END - PLAYER_HP_OFFSET)
        enemy_raw = analyzer.read_bytes(anchor + ENEMY_BASE_OFFSET, ENEMY_COUNT * ENEMY_STRIDE)
        sprite_raw = analyzer.read_bytes(anchor + SPRITE_BASE_OFFSET, ENEMY_COUNT * SPRITE_STRIDE)
        coord_span = PLAYER_Z_OFFSET - PLAYER_X_OFFSET + 2
        coord_raw = analyzer.read_bytes(anchor + PLAYER_X_OFFSET, coord_span)
        angle_bytes = analyzer.read_bytes(anchor + PLAYER_ANGLE_OFFSET, 2)
    except Exception as exc:
        return CombatReadResult(None, CombatReadDiagnostics('read_error', f'{type(exc).__name__}'))
    if len(player) != PLAYER_BLOCK_END - PLAYER_HP_OFFSET or len(enemy_raw) != ENEMY_COUNT * ENEMY_STRIDE or len(sprite_raw) != ENEMY_COUNT * SPRITE_STRIDE or (len(coord_raw) != PLAYER_Z_OFFSET - PLAYER_X_OFFSET + 2) or (len(angle_bytes) != 2):
        return CombatReadResult(None, CombatReadDiagnostics('short_read', f'player={len(player)} enemy={len(enemy_raw)} sprite={len(sprite_raw)} coord={len(coord_raw)} angle={len(angle_bytes)}'))
    php = _u16(player, 0)
    pmax = _u16(player, PLAYER_MAX_HP_OFFSET - PLAYER_HP_OFFSET)
    pexp = _u32(player, PLAYER_EXP_OFFSET - PLAYER_HP_OFFSET)
    if not (1 <= pmax <= 32767 and php <= pmax):
        return CombatReadResult(None, CombatReadDiagnostics('invalid_player', f'hp={php}/{pmax} exp={pexp}'))
    px = _u16(coord_raw, 0)
    pz = _u16(coord_raw, PLAYER_Z_OFFSET - PLAYER_X_OFFSET)
    angle_raw = _u16(angle_bytes, 0)
    angle_deg = ((angle_raw & PLAYER_ANGLE_MASK) - PLAYER_ANGLE_NORTH) * 360.0 / 512.0 % 360.0
    actor_pair = None
    try:
        pair_raw = analyzer.read_bytes(anchor + COMBAT_ACTOR_SOURCE_OFFSET, 4)
        if len(pair_raw) == 4:
            actor_pair = (_u16(pair_raw, 0), _u16(pair_raw, 2))
    except Exception:
        pass
    enemies: list[EnemySnapshot] = []
    slot_details: list[str] = []
    for slot in range(ENEMY_COUNT):
        roff = slot * ENEMY_STRIDE
        soff = slot * SPRITE_STRIDE
        rec = enemy_raw[roff:roff + ENEMY_STRIDE]
        sprite = sprite_raw[soff:soff + SPRITE_STRIDE]
        sprite_data = _u16(sprite, SPRITE_DATA_OFFSET)
        sprite_flat = sprite[SPRITE_FLAT_OFFSET]
        sprite_flags = _u16(sprite, SPRITE_FLAGS_OFFSET)
        if sprite_flags & SPRITE_UNUSED_FLAG:
            slot_details.append(f'{slot}:unused anim_flat={sprite_flat} flags=0x{sprite_flags:04X} data={sprite_data}')
            continue
        race_id = rec[4]
        class_id = rec[5]
        level = rec[6]
        name = _enemy_record_name(rec)
        hp = _i16(rec, ENEMY_HP_OFFSET)
        max_hp = _u16(rec, ENEMY_MAX_HP_OFFSET)
        stamina = _stamina_display_value(_u16(rec, ENEMY_STAMINA_OFFSET))
        max_stamina = calc_max_stamina_256(rec[ENEMY_CURRENT_ATTRIBUTES_OFFSET], rec[ENEMY_CURRENT_ATTRIBUTES_OFFSET + 5])
        spell_points = _u16(rec, ENEMY_SPELL_POINTS_OFFSET)
        max_spell_points = _u16(rec, ENEMY_MAX_SPELL_POINTS_OFFSET)
        status = _u16(rec, ENEMY_STATUS_OFFSET)
        if not (1 <= level <= 100 and 1 <= max_hp <= 32767 and (hp <= max_hp)):
            slot_details.append(f'{slot}:shape race={race_id} class={class_id} level={level} hp={hp}/{max_hp} flags=0x{sprite_flags:04X} data={sprite_data}')
            continue
        seed = _u32(rec, 0)
        x = _u16(sprite, 0)
        z = _u16(sprite, 2)
        y = _u16(sprite, 4)
        enemies.append(EnemySnapshot(slot=slot, identity=(seed, race_id, class_id, max_hp), race_id=race_id, class_id=class_id, level=level, name=name, sprite_flat=sprite_flat, hp=hp, max_hp=max_hp, stamina=stamina, max_stamina=max_stamina, spell_points=spell_points, max_spell_points=max_spell_points, experience=_u32(rec, ENEMY_EXP_OFFSET), status_flags=status, x=x, y=y, z=z, sprite_flags=sprite_flags, sprite_frame=sprite[SPRITE_FRAME_OFFSET], sprite_data=sprite_data))
        slot_details.append(f'{slot}:live name={name!r} anim_flat={sprite_flat} frame={sprite[SPRITE_FRAME_OFFSET]} race={race_id} class={class_id} level={level} hp={hp}/{max_hp} stamina={stamina}/{max_stamina} spell={spell_points}/{max_spell_points} status=0x{status:04X} flags=0x{sprite_flags:04X} data={sprite_data} pos=({x},{z},{y})')
    snapshot = CombatSnapshot(player_hp=php, player_max_hp=pmax, player_experience=pexp, player_x=px, player_z=pz, player_angle_deg=angle_deg, enemies=tuple(enemies), actor_pair=actor_pair)
    detail = f'player={php}/{pmax} exp={pexp} pair={actor_pair} pos=({px},{pz}) angle={angle_deg:.1f} enemies={len(enemies)}; ' + '; '.join(slot_details)
    return CombatReadResult(snapshot, CombatReadDiagnostics('ok', detail))

def read_combat_snapshot(analyzer, anchor: int) -> Optional[CombatSnapshot]:
    return read_combat_snapshot_detailed(analyzer, anchor).snapshot

class CombatTracker:
    ACTIVE_HOLD_POLLS = 40
    RESULT_HOLD_POLLS = 50

    def __init__(self) -> None:
        self._previous: Optional[CombatSnapshot] = None
        self._previous_visible: Optional[CombatSnapshot] = None
        self._seen_visible: set[tuple[int, tuple[int, int, int, int]]] = set()
        self._proven_visible: dict[tuple[int, tuple[int, int, int, int]], tuple[tuple[int, int], tuple[int, int]]] = {}
        self._serial = 0
        self._history: deque[CombatEvent] = deque(maxlen=64)
        self._active_left = 0
        self._result_left = 0
        self._target_key: Optional[tuple[int, tuple[int, int, int, int]]] = None
        self._damage_dealt = 0
        self._damage_received = 0
        self._experience_gained = 0
        self._defeated: list[EnemySnapshot] = []
        self._attack_diagnostic_counts: dict[str, int] = {}
        self._actor_pair_contiguous = False

    def reset(self) -> None:
        self._previous = None
        self._previous_visible = None
        self._seen_visible.clear()
        self._proven_visible.clear()
        self._history.clear()
        self._active_left = 0
        self._result_left = 0
        self._target_key = None
        self._attack_diagnostic_counts.clear()
        self._actor_pair_contiguous = False
        self._clear_encounter()

    def _clear_encounter(self) -> None:
        self._history.clear()
        self._damage_dealt = 0
        self._damage_received = 0
        self._experience_gained = 0
        self._defeated.clear()

    def _attack_diagnostic(self, kind: str, detail: str) -> tuple[str, ...]:
        count = self._attack_diagnostic_counts.get(kind, 0) + 1
        self._attack_diagnostic_counts[kind] = count
        if count <= 4 or count & count - 1 == 0:
            return (f'{kind} sample={count} {detail}',)
        return ()

    @staticmethod
    def _attacked_by_player(snapshot, previous) -> frozenset:
        slots = set()
        for snap in (snapshot, previous):
            pair = snap.actor_pair if snap is not None else None
            if pair is None or pair[0] != PLAYER_NPC_DATA_OFFSET:
                continue
            target = pair[1]
            if 0 <= target < ENEMY_COUNT * ENEMY_STRIDE and target % ENEMY_STRIDE == 0:
                slots.add(target // ENEMY_STRIDE)
        return frozenset(slots)

    @staticmethod
    def _hit_by_player_in_fan(snapshot, previous, fan_slots, attacked) -> frozenset:
        if previous is None or not attacked:
            return frozenset()
        prev_by_slot = {enemy.slot: enemy for enemy in previous.enemies}
        dropped = [enemy for enemy in snapshot.enemies if (old := prev_by_slot.get(enemy.slot)) is not None and old.identity == enemy.identity and (enemy.hp < old.hp)]
        if not any((enemy.slot in attacked and enemy.sprite_data == enemy.slot * ENEMY_STRIDE for enemy in dropped)):
            return frozenset()
        return frozenset((enemy.slot for enemy in dropped)) & fan_slots

    @staticmethod
    def _proof_cells(snapshot, enemy):
        return ((int(snapshot.player_x), int(snapshot.player_z)), (enemy.x // _ARENA_UNITS_PER_TILE, enemy.y // _ARENA_UNITS_PER_TILE))

    def update(self, snapshot: Optional[CombatSnapshot], *, enabled: bool, player_damage_observations: Optional[tuple[PlayerDamageObservation, ...]]=None, visible_slots: Optional[frozenset[int]]=None, fan_slots: Optional[frozenset[int]]=None) -> Optional[CombatView]:
        if not enabled:
            self._actor_pair_contiguous = False
            return None
        if snapshot is None:
            self.reset()
            return None
        previous = self._previous
        sight_notes: list[str] = []
        previous_visible = self._previous_visible
        previous_known_alive = bool(previous and any((not enemy.dead and (enemy.slot, enemy.identity) in self._seen_visible for enemy in previous.enemies)))
        self._previous = snapshot
        attacked = self._attacked_by_player(snapshot, previous)
        if visible_slots is not None:
            fan = fan_slots or frozenset()
            blocked = fan - visible_slots
            hit = self._hit_by_player_in_fan(snapshot, previous, fan, attacked) & blocked if blocked else frozenset()
            alive = {(enemy.slot, enemy.identity): enemy for enemy in snapshot.enemies if not enemy.dead}
            kept = {}
            for key, cells in self._proven_visible.items():
                enemy = alive.get(key)
                if enemy is None:
                    reason = 'gone'
                elif enemy.slot not in blocked:
                    reason = 'visible' if enemy.slot in visible_slots else 'out_of_fan'
                elif self._proof_cells(snapshot, enemy) != cells:
                    reason = 'moved'
                else:
                    kept[key] = cells
                    continue
                sight_notes.append(f'proof_dropped=slot{key[0]}:{reason}')
            for enemy in snapshot.enemies:
                if enemy.slot in hit:
                    kept[enemy.slot, enemy.identity] = self._proof_cells(snapshot, enemy)
            self._proven_visible = kept
            proven_slots = {slot for slot, _identity in self._proven_visible}
            if hit:
                sight_notes.append(f'hit_in_fan={sorted(hit)}')
            visible_slots = visible_slots | hit | proven_slots
            sight_notes.append(f'final_visible={sorted(visible_slots)} proven={sorted(proven_slots)}')
        visible_snapshot = snapshot if visible_slots is None else replace(snapshot, enemies=tuple((enemy for enemy in snapshot.enemies if enemy.slot in visible_slots)))
        self._previous_visible = visible_snapshot
        raw_alive = any((not enemy.dead for enemy in snapshot.enemies))
        previous_raw_alive = bool(previous and any((not enemy.dead for enemy in previous.enemies)))
        prev_by_slot = {enemy.slot: enemy for enemy in previous.enemies} if previous is not None else {}
        current_keys = {(enemy.slot, enemy.identity) for enemy in snapshot.enemies if not enemy.dead}
        encountered_before = set(self._seen_visible)
        self._seen_visible.intersection_update(current_keys)
        if self._target_key not in current_keys:
            self._target_key = None
        visible_keys = {(enemy.slot, enemy.identity) for enemy in visible_snapshot.enemies if not enemy.dead}
        visible_slots_now = {slot for slot, _identity in visible_keys}
        previously_visible_keys = {(enemy.slot, enemy.identity) for enemy in previous_visible.enemies} if previous_visible is not None else set()
        events: list[CombatEvent] = []
        deaths: list[int] = []
        unseen_defeats: list[tuple[int, tuple[int, int, int, int]]] = []
        newly_live = [enemy for enemy in snapshot.enemies if (enemy.slot, enemy.identity) in visible_keys and (enemy.slot, enemy.identity) not in self._seen_visible]
        newly_live.extend((prev_by_slot[enemy.slot] for enemy in visible_snapshot.enemies if enemy.dead and (old := prev_by_slot.get(enemy.slot)) is not None and (old.identity == enemy.identity) and (not old.dead) and ((enemy.slot, enemy.identity) not in encountered_before) and ((enemy.slot, enemy.identity) not in previously_visible_keys)))
        self._seen_visible.update(visible_keys)
        for enemy in newly_live:
            self._serial += 1
            events.append(CombatEvent(serial=self._serial, kind='enemy_encountered', amount=0, enemy=enemy))
        for enemy in snapshot.enemies:
            old = prev_by_slot.get(enemy.slot)
            if old is None or old.identity != enemy.identity:
                continue
            recognized = enemy.slot in (visible_slots if visible_slots is not None else range(ENEMY_COUNT)) or (enemy.slot, enemy.identity) in previously_visible_keys or (enemy.slot, enemy.identity) in encountered_before
            if enemy.hp < old.hp and recognized:
                self._serial += 1
                amount = old.hp - enemy.hp
                events.append(CombatEvent(serial=self._serial, kind='enemy_damage', amount=amount, enemy=enemy))
                if not enemy.dead:
                    self._target_key = (enemy.slot, enemy.identity)
            if enemy.dead and (not old.dead) and recognized:
                self._serial += 1
                deaths.append(len(events))
                events.append(CombatEvent(serial=self._serial, kind='enemy_defeated', amount=max(0, old.hp - enemy.hp), enemy=enemy))
                if self._target_key == (enemy.slot, enemy.identity):
                    self._target_key = None
            elif enemy.dead and (not old.dead):
                unseen_defeats.append((enemy.slot, enemy.identity))
        if player_damage_observations is not None:
            if raw_alive or previous_raw_alive:
                for observation in player_damage_observations:
                    source_enemy = None
                    source = observation.source
                    if source is not None:
                        source_enemy = next((enemy for enemy in snapshot.enemies if enemy.slot == source.slot and enemy.identity == source.identity and (not enemy.dead)), None)
                        if source_enemy is None and previous is not None:
                            source_enemy = next((enemy for enemy in previous.enemies if enemy.slot == source.slot and enemy.identity == source.identity and (not enemy.dead)), None)
                    unnamed_source = None
                    if source_enemy is not None and (source_enemy.slot, source_enemy.identity) not in self._seen_visible and ((source_enemy.slot, source_enemy.identity) not in encountered_before):
                        unnamed_source = (source_enemy.slot, source_enemy.identity)
                        source_enemy = None
                    if source_enemy is not None and (source_enemy.slot, source_enemy.identity) in self._seen_visible:
                        self._target_key = (source_enemy.slot, source_enemy.identity)
                    self._serial += 1
                    events.append(CombatEvent(serial=self._serial, kind='player_damage', amount=observation.amount, enemy=source_enemy, player_hp=observation.hp, player_max_hp=observation.max_hp, unnamed_source=unnamed_source))
        elif previous is not None and snapshot.player_hp < previous.player_hp:
            self._serial += 1
            events.append(CombatEvent(serial=self._serial, kind='player_damage', amount=previous.player_hp - snapshot.player_hp, player_hp=snapshot.player_hp, player_max_hp=snapshot.player_max_hp))
        attack_diagnostics: list[str] = []
        pair = snapshot.actor_pair
        pair_changed = bool(self._actor_pair_contiguous and previous is not None and (previous.actor_pair is not None) and (pair is not None) and (pair != previous.actor_pair))
        if pair_changed:
            source, destination = pair
            enemy_offset = destination if source == PLAYER_NPC_DATA_OFFSET else source if destination == PLAYER_NPC_DATA_OFFSET else -1
            paired_enemy = next((enemy for enemy in snapshot.enemies if enemy_offset == enemy.slot * ENEMY_STRIDE and enemy.sprite_data == enemy_offset and (not enemy.dead)), None)
            known = bool(paired_enemy is not None and (paired_enemy.slot, paired_enemy.identity) in self._seen_visible)
            hp_event = any((event.kind in ('enemy_damage', 'player_damage', 'enemy_defeated') for event in events))
            selected = bool(known and (not hp_event))
            if selected:
                self._target_key = (paired_enemy.slot, paired_enemy.identity)
            attack_diagnostics.extend(self._attack_diagnostic('actor_pair_change', f"old={previous.actor_pair} new={pair} slot={(paired_enemy.slot if paired_enemy else '-')} known={known} visible={bool(paired_enemy and paired_enemy.slot in visible_slots_now)} hp_event={hp_event} center={selected}"))
        if previous is not None:
            for enemy in snapshot.enemies:
                old = prev_by_slot.get(enemy.slot)
                if old is None or old.identity != enemy.identity or enemy.dead or ((enemy.slot, enemy.identity) not in self._seen_visible) or (not old.sprite_flags & 16) or enemy.sprite_flags & 16:
                    continue
                attack_diagnostics.extend(self._attack_diagnostic('sprite_bit10_fall', f'slot={enemy.slot} flags=0x{old.sprite_flags:04X}->0x{enemy.sprite_flags:04X} frame={old.sprite_frame}->{enemy.sprite_frame} enemy_hp={old.hp}->{enemy.hp} player_hp={previous.player_hp}->{snapshot.player_hp} pair={pair} visible={enemy.slot in visible_slots_now}'))
        xp_gain = max(0, snapshot.player_experience - previous.player_experience) if previous is not None else 0
        if xp_gain and previous is not None:
            present = {(enemy.slot, enemy.identity) for enemy in snapshot.enemies}
            for old in previous.enemies:
                key = (old.slot, old.identity)
                if old.dead or key in present or old.hp >= old.max_hp:
                    continue
                if old.slot not in attacked:
                    continue
                if key not in encountered_before:
                    unseen_defeats.append(key)
                    continue
                self._serial += 1
                deaths.append(len(events))
                events.append(CombatEvent(serial=self._serial, kind='enemy_defeated', amount=0, enemy=old))
                if self._target_key == key:
                    self._target_key = None
        if xp_gain:
            for key in dict.fromkeys(unseen_defeats):
                self._serial += 1
                deaths.append(len(events))
                events.append(CombatEvent(serial=self._serial, kind='enemy_defeated', amount=0, unnamed_source=key))
        if len(deaths) == 1 and xp_gain:
            index = deaths[0]
            events[index] = replace(events[index], experience_gain=xp_gain)
        elif xp_gain:
            self._serial += 1
            events.append(CombatEvent(serial=self._serial, kind='experience', amount=xp_gain, experience_gain=xp_gain))
        if deaths:
            rank = {'enemy_encountered': 0, 'player_damage': 1}
            serials = sorted((event.serial for event in events))
            ordered = sorted(events, key=lambda event: rank.get(event.kind, 2))
            events = [replace(event, serial=serial) for event, serial in zip(ordered, serials)]
        if events:
            new_encounter = any((event.kind == 'enemy_encountered' for event in events))
            if new_encounter and (not previous_known_alive) or (self._active_left == 0 and self._result_left == 0):
                self._clear_encounter()
                if new_encounter:
                    self._result_left = 0
            self._active_left = self.ACTIVE_HOLD_POLLS
            if any((e.kind == 'enemy_defeated' and e.enemy is not None for e in events)):
                self._result_left = self.RESULT_HOLD_POLLS
            for event in events:
                self._history.append(event)
                if event.kind == 'enemy_damage':
                    self._damage_dealt += event.amount
                elif event.kind == 'player_damage':
                    self._damage_received += event.amount
                elif event.kind == 'enemy_defeated' and event.enemy is not None:
                    self._defeated.append(event.enemy)
                if event.experience_gain:
                    self._experience_gained += event.experience_gain
        else:
            self._active_left = max(0, self._active_left - 1)
            self._result_left = max(0, self._result_left - 1)
        known_enemies = tuple((enemy for enemy in snapshot.enemies if not enemy.dead and (enemy.slot, enemy.identity) in self._seen_visible))
        if known_enemies:
            self._active_left = self.ACTIVE_HOLD_POLLS
        elif previous_known_alive and (not raw_alive) and (not events) and (self._result_left == 0):
            self._active_left = 0
            self._target_key = None
        target = next((e for e in visible_snapshot.enemies if (e.slot, e.identity) == self._target_key and (not e.dead)), None)
        self._actor_pair_contiguous = True
        return CombatView(snapshot=visible_snapshot, events=tuple(events), history=tuple(self._history), target=target, show_active=bool(known_enemies) or self._active_left > 0, show_result=self._result_left > 0, damage_dealt=self._damage_dealt, damage_received=self._damage_received, experience_gained=self._experience_gained, defeated=tuple(self._defeated), known_enemies=known_enemies, attack_diagnostics=tuple(attack_diagnostics), unseen_defeats=tuple(unseen_defeats), sight_note=' '.join(sight_notes))
__all__ = ['CombatEvent', 'CombatReadDiagnostics', 'CombatReadResult', 'CombatSnapshot', 'CombatTracker', 'CombatView', 'EnemySnapshot', 'CombatSource', 'PlayerDamageObservation', 'PlayerHealthObserver', 'read_player_health_sample', 'PlayerHealthSample', 'ENEMY_ATTACK_FRAMES', 'read_combat_snapshot', 'read_combat_snapshot_detailed']
