from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Optional
from hierarchy_state import SeparationHierarchy
COMBAT_INFO_OWNER = 'combat_info'
PASSIVE_PANEL_OWNERS = frozenset({COMBAT_INFO_OWNER})
PASSIVE_DISPLAY_ALLOWED_OWNERS: tuple[str, ...] = ('',) + tuple(sorted(PASSIVE_PANEL_OWNERS))
ARENA_OVERLAY_ALLOWED_OWNERS: tuple[str, ...] = PASSIVE_DISPLAY_ALLOWED_OWNERS + ('trigger',)
TRANSIENT_MESSAGE_OWNERS: tuple[str, ...] = ('', 'trigger', 'red_text', 'red_text_dialog', 'gold_drop', 'c1_runtime_dialog') + tuple(sorted(PASSIVE_PANEL_OWNERS))

@dataclass(frozen=True)
class SpeechCue:
    text: str
    group: Optional[str] = None
    cancel_group: Optional[str] = None

@dataclass(frozen=True)
class PollFrame:
    top_level: str = 'pregame'
    screen_id: Optional[str] = None
    img_name: str = ''
    panel_owner: str = ''
    hierarchy: SeparationHierarchy = field(default_factory=SeparationHierarchy)

    @classmethod
    def from_window(cls, window, *, hierarchy: Optional[SeparationHierarchy]=None) -> 'PollFrame':
        return cls(top_level=getattr(window, '_top_level_state', 'pregame'), screen_id=getattr(window, '_screen_id_prev', None), img_name=getattr(window, '_img_name_prev', '') or '', panel_owner=getattr(window, '_panel_owner', '') or '', hierarchy=hierarchy if hierarchy is not None else SeparationHierarchy.from_window(window))

@dataclass(frozen=True)
class DisplayIntent:
    kind: str
    panel_owner: str = ''
    mode: Optional[str] = None
    floor_mode: Optional[str] = None
    en: str = ''
    ja: str = ''
    panel_en: Optional[str] = None
    panel_ja: Optional[str] = None
    list_title_ja: Optional[str] = None
    items: Any = None
    remaining: Optional[int] = None
    title: str = ''
    update_panel: bool = True
    update_tab: bool = True
    keep_owner: bool = False
    clear_place_list: bool = False
    clear_travel_table: bool = False
    priority: int = 0
    reason: str = ''
    allowed_current_owners: Optional[tuple[str, ...]] = None
    closed_owner: str = ''
    notify_close: bool = True
    speech_role: Optional[str] = None
    speech_text: Optional[str] = None
    speech_action: str = 'replace'
    speech_event_id: Optional[int] = None
    speech_cues: tuple[SpeechCue, ...] = ()
    log_enabled: bool = True
    gate_as_ownerless: bool = False

    @classmethod
    def translation(cls, panel_owner: str, en: str, ja: str, *, mode: Optional[str]='translate', panel_en: Optional[str]=None, panel_ja: Optional[str]=None, update_panel: bool=True, update_tab: bool=True, keep_owner: bool=False, clear_place_list: bool=False, priority: int=0, reason: str='', allowed_current_owners: Optional[tuple[str, ...]]=None, speech_role: Optional[str]=None, speech_text: Optional[str]=None, speech_action: str='replace', log_enabled: bool=True, floor_mode: Optional[str]=None) -> 'DisplayIntent':
        return cls(kind='translation', panel_owner=panel_owner, mode=mode, floor_mode=floor_mode, en=en, ja=ja, panel_en=panel_en, panel_ja=panel_ja, update_panel=update_panel, update_tab=update_tab, keep_owner=keep_owner, clear_place_list=clear_place_list, priority=priority, reason=reason, allowed_current_owners=allowed_current_owners, speech_role=speech_role, speech_text=speech_text, speech_action=speech_action, log_enabled=log_enabled)

    @classmethod
    def panel_translation(cls, panel_en: str, panel_ja: str, *, priority: int=0, reason: str='', speech_role: Optional[str]=None, speech_text: Optional[str]=None, speech_action: str='replace', log_enabled: bool=True, panel_owner: str='') -> 'DisplayIntent':
        return cls(kind='translation', panel_owner=panel_owner, mode=None, en='', ja='', panel_en=panel_en, panel_ja=panel_ja, update_tab=False, update_panel=True, keep_owner=not panel_owner, gate_as_ownerless=bool(panel_owner), priority=priority, reason=reason, speech_role=speech_role, speech_text=speech_text, speech_action=speech_action, log_enabled=log_enabled)

    @classmethod
    def clear(cls, panel_owner: str='', *, mode: Optional[str]='translate', clear_place_list: bool=False, clear_travel_table: bool=False, priority: int=0, reason: str='', allowed_current_owners: Optional[tuple[str, ...]]=None, closed_owner: str='', notify_close: bool=True) -> 'DisplayIntent':
        return cls(kind='clear', panel_owner=panel_owner, mode=mode, clear_place_list=clear_place_list, clear_travel_table=clear_travel_table, priority=priority, reason=reason, allowed_current_owners=allowed_current_owners, closed_owner=closed_owner, notify_close=notify_close)

    @classmethod
    def clear_if_owner(cls, panel_owner: str, *, mode: Optional[str]=None, clear_place_list: bool=False, clear_travel_table: bool=False, priority: int=0, reason: str='', notify_close: bool=True) -> 'DisplayIntent':
        return cls(kind='clear_if_owner', panel_owner=panel_owner, mode=mode, clear_place_list=clear_place_list, clear_travel_table=clear_travel_table, priority=priority, reason=reason, notify_close=notify_close)

    @classmethod
    def release_if_owner(cls, panel_owner: str, *, mode: Optional[str]=None, priority: int=0, reason: str='') -> 'DisplayIntent':
        return cls(kind='release_if_owner', panel_owner=panel_owner, mode=mode, priority=priority, reason=reason)

    @classmethod
    def claim_owner(cls, panel_owner: str, *, mode: Optional[str]=None, priority: int=0, reason: str='', closed_owner: str='') -> 'DisplayIntent':
        return cls(kind='claim_owner', panel_owner=panel_owner, mode=mode, priority=priority, reason=reason, closed_owner=closed_owner)

    @classmethod
    def panel_mode(cls, mode: str, *, priority: int=0, reason: str='') -> 'DisplayIntent':
        return cls(kind='panel_mode', mode=mode, priority=priority, reason=reason)

    @classmethod
    def shop_buy_list(cls, panel_owner: str, items: list, panel_en: str, panel_ja: str, *, priority: int=0, reason: str='') -> 'DisplayIntent':
        return cls(kind='shop_buy_list', panel_owner=panel_owner, mode='shop_buy', items=items, panel_en=panel_en, panel_ja=panel_ja, priority=priority, reason=reason)

    @classmethod
    def facility_list(cls, panel_owner: str, items: list, panel_en: str, panel_ja: str, *, list_title_ja: Optional[str]=None, priority: int=0, reason: str='') -> 'DisplayIntent':
        return cls(kind='facility_list', panel_owner=panel_owner, mode='facility_list', items=items, panel_en=panel_en, panel_ja=panel_ja, list_title_ja=list_title_ja, priority=priority, reason=reason)

    @classmethod
    def spellbook_list(cls, panel_owner: str, items: list, panel_en: str, panel_ja: str, *, list_title_ja: Optional[str]=None, priority: int=0, reason: str='') -> 'DisplayIntent':
        return cls(kind='spellbook', panel_owner=panel_owner, mode='spellbook', items=items, panel_en=panel_en, panel_ja=panel_ja, list_title_ja=list_title_ja, priority=priority, reason=reason)

    @classmethod
    def item_pickup_list(cls, panel_owner: str, items: list, remaining: int, *, priority: int=0, reason: str='') -> 'DisplayIntent':
        return cls(kind='item_pickup_list', panel_owner=panel_owner, mode='item_pickup', items=items, remaining=remaining, priority=priority, reason=reason)

    @classmethod
    def load_screen_slots(cls, panel_owner: str, slot_data: list, *, priority: int=0, reason: str='') -> 'DisplayIntent':
        return cls(kind='load_screen_slots', panel_owner=panel_owner, mode='load_screen', items=slot_data, priority=priority, reason=reason)

    @classmethod
    def equipment_list(cls, panel_owner: str, title: str, items: list, *, panel_en: Optional[str]=None, panel_ja: Optional[str]=None, priority: int=0, reason: str='') -> 'DisplayIntent':
        return cls(kind='equipment_list', panel_owner=panel_owner, mode='equipment', title=title, items=items, panel_en=panel_en, panel_ja=panel_ja, priority=priority, reason=reason)

    @classmethod
    def spell_detail(cls, panel_owner: str, data: dict, *, panel_en: str='', panel_ja: str='', priority: int=0, reason: str='') -> 'DisplayIntent':
        return cls(kind='spell_detail', panel_owner=panel_owner, mode='spell_detail', items=data, panel_en=panel_en, panel_ja=panel_ja, priority=priority, reason=reason)

    @classmethod
    def travel_table(cls, panel_owner: str, rows: list, *, title: str='', panel_en: str='', panel_ja: str='', speech_role: Optional[str]=None, speech_text: Optional[str]=None, speech_action: str='replace', log_enabled: bool=True, priority: int=0, reason: str='') -> 'DisplayIntent':
        return cls(kind='travel_table', panel_owner=panel_owner, mode='travel_table', items=rows, title=title, panel_en=panel_en, panel_ja=panel_ja, speech_role=speech_role, speech_text=speech_text, speech_action=speech_action, log_enabled=log_enabled, priority=priority, reason=reason)

    @classmethod
    def journal_entries(cls, panel_owner: str, entries: list, *, panel_en: str='', panel_ja: str='', speech_role: Optional[str]=None, speech_text: Optional[str]=None, speech_action: str='replace', log_enabled: bool=True, priority: int=0, reason: str='') -> 'DisplayIntent':
        return cls(kind='journal_entries', panel_owner=panel_owner, mode='journal', items=entries, panel_en=panel_en, panel_ja=panel_ja, speech_role=speech_role, speech_text=speech_text, speech_action=speech_action, log_enabled=log_enabled, priority=priority, reason=reason)

    @classmethod
    def combat_info(cls, data: dict, *, mode: str, panel_en: str='', panel_ja: str='', speech_role: Optional[str]=None, speech_text: Optional[str]=None, speech_event_id: Optional[int]=None, speech_cues: tuple[SpeechCue, ...]=(), priority: int=-10, reason: str='combat_info') -> 'DisplayIntent':
        return cls(kind='combat_info', panel_owner=COMBAT_INFO_OWNER, mode=mode, items=data, panel_en=panel_en, panel_ja=panel_ja, priority=priority, reason=reason, allowed_current_owners=PASSIVE_DISPLAY_ALLOWED_OWNERS, speech_role=speech_role, speech_text=speech_text, speech_action='queue_reannounce', speech_event_id=speech_event_id, speech_cues=speech_cues, log_enabled=False)

    @classmethod
    def place_list(cls, panel_owner: str, items: list, *, title: str='', panel_en: str='', panel_ja: str='', priority: int=0, reason: str='') -> 'DisplayIntent':
        return cls(kind='place_list', panel_owner=panel_owner, mode='place_list', title=title, items=items, panel_en=panel_en, panel_ja=panel_ja, priority=priority, reason=reason)
__all__ = ['DisplayIntent', 'PollFrame']
