from __future__ import annotations
import copy
import logging
from pathlib import Path
from typing import Literal, Optional
from PySide6.QtCore import QPointF, Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget
LocationType = Literal['dungeon', 'city', 'interior', 'wilderness', 'unknown']
import assist_settings as settings
import i18n_helper as i18n
from assist_log import RECOGNITION_LEVEL as _RECOG_LEVEL
from common_draw.automap_canvas import AutomapCanvas, CanvasData, FacilityEntranceMarker
from controllers.map_ext_lifecycle import get_lifecycle
from normal_play.map import MapContext
from normal_play.map.base import MapPollResult
from normal_play.map.dispatcher import get_dispatcher
from services.map_ext_store import get_store
_log = logging.getLogger('tab_map')

class TabMap(QWidget):

    def __init__(self, parent: Optional[QWidget]=None, name: str='map') -> None:
        super().__init__(parent)
        self._name = name
        self._current_view = CanvasData()
        self._place_label = QLabel('', self)
        self._place_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._place_label.setObjectName('mapPlaceLabel')
        self._place_label.setStyleSheet('QLabel#mapPlaceLabel {  padding: 4px 8px;  color: #c9d1e0;  font-weight: bold;  background: #1a2635;  border-bottom: 1px solid #2a4258;}')
        self._canvas = AutomapCanvas(self)
        self._canvas.setObjectName(f'AssistMapCanvas:{name}')
        self._canvas.refresh_requested.connect(self.request_automap_import)
        self._canvas.facility_selected.connect(self._show_facility_selection)
        self._facility_popup = QLabel('', self._canvas)
        self._facility_popup.setTextFormat(Qt.TextFormat.PlainText)
        self._facility_popup.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._facility_popup.setStyleSheet('padding: 6px 9px; color: #f0e6d2; background: #202b3a;border: 1px solid #6f8299; border-radius: 4px;font-weight: bold;')
        self._facility_popup.setVisible(False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._place_label, 0)
        layout.addWidget(self._canvas, 1)
        self._dispatcher = get_dispatcher()
        self._wall_los_enabled: bool = False
        self.apply_settings()

    def set_door_keys(self, keys: tuple[int, ...], orientation) -> None:
        strip = getattr(self, '_door_key_strip', None)
        if strip is None:
            if not keys:
                return
            from tabs.door_key_strip import DoorKeyStrip
            strip = DoorKeyStrip(self._canvas)
            self._door_key_strip = strip
        strip.set_keys(keys, orientation)

    def apply_settings(self) -> None:
        self._wall_los_enabled = bool(settings.get('map_wall_line_of_sight', False))
        cheat = bool(settings.get('cheat_enabled', False))
        reveal = bool(settings.get('cheat_reveal_map', False))
        self._canvas.set_reveal_all(cheat and reveal)
        self._canvas.set_show_unexplored_floor(bool(settings.get('map_show_unexplored_floor', False)))
        self._canvas.set_center_on_player(bool(settings.get('map_center_on_player', True)))
        self._canvas.set_show_grid(bool(settings.get('map_show_grid', True)))
        self._canvas.set_show_chunk_grid(bool(settings.get('map_show_chunk_grid', True)))
        self._canvas.set_show_chunk_coords(bool(settings.get('map_show_chunk_coords', True)))
        self._canvas.set_show_recenter_lines(bool(settings.get('map_show_recenter_lines', False)))
        self._canvas.set_chunk_coord_font_size(int(settings.get('map_chunk_coord_font_size', 10)))
        self._canvas.set_map_expression(hidden_door=bool(settings.get('map_express_hidden_door', True)), wall_chasm=bool(settings.get('map_express_wall_chasm', True)), wall_passage=bool(settings.get('map_express_wall_passage', True)), wall_lava=bool(settings.get('map_express_wall_lava', True)), treasure=bool(settings.get('map_express_treasure', True)), facilities=bool(settings.get('map_express_facilities', True)), quest_treasure=bool(settings.get('map_express_quest_treasure', True)))
        self._canvas.set_pipe_under(enabled=bool(settings.get('map_pipe_under', True)), opacity=int(settings.get('map_pipe_opacity', 100)))
        self._canvas.set_color_overrides(settings.get('map_colors', {}))
        self._canvas.set_treasure_mark(str(settings.get('map_treasure_mark', '') or ''))
        self._canvas.retranslate_ui()

    def _facility_type_text(self, kind: str) -> str:
        return i18n.tr(f'map.facility_{kind}')

    def _show_facility_selection(self, selection: tuple[FacilityEntranceMarker, QPointF] | None) -> None:
        if selection is None:
            self._facility_popup.clear()
            self._facility_popup.setVisible(False)
            return
        marker, position = selection
        facility = self._facility_type_text(marker.kind)
        if marker.display_name is None:
            text = facility
        else:
            name = marker.display_name or i18n.tr('map.facility_name_unavailable')
            text = i18n.tr('map.facility_selected', facility=facility, name=name)
        self._facility_popup.setText(text)
        self._facility_popup.adjustSize()
        margin = 4
        gap = 10
        x = int(position.x()) + gap
        y = int(position.y()) + gap
        x = max(margin, min(x, self._canvas.width() - self._facility_popup.width() - margin))
        if y + self._facility_popup.height() + margin > self._canvas.height():
            y = int(position.y()) - self._facility_popup.height() - gap
        y = max(margin, min(y, self._canvas.height() - self._facility_popup.height() - margin))
        self._facility_popup.move(x, y)
        self._facility_popup.raise_()
        self._facility_popup.setVisible(True)

    def request_automap_import(self) -> None:
        self._dispatcher.request_automap_import()

    def reset_progress(self) -> None:
        self._dispatcher.reset_progress()
        try:
            get_lifecycle().on_load()
        except Exception:
            _log.exception('map_ext on_load failed')

    def reset_coordinate_continuity(self) -> None:
        self._dispatcher.reset_coordinate_continuity()

    def update_map_state(self, mif_name: Optional[str], player_tile_x: Optional[float], player_tile_y: Optional[float], angle_deg: Optional[float], player_floor: int=0, place_text: Optional[str]=None, location_name: Optional[str]=None, location_ref=None, analyzer=None, anchor: Optional[int]=None, interior_mif_name: Optional[str]=None, in_interior: Optional[bool]=None, area: Optional[str]=None, item_pickup_kinds: frozenset=frozenset(), dungeon_floor: Optional[int]=None, dungeon_floor_fresh: Optional[int]=None, suppress_map: bool=False, suppress_reason: str='') -> Optional[MapPollResult]:
        _save_dir = str(settings.get('save_dir', ''))
        ctx = MapContext(mif_name=mif_name, interior_mif_name=interior_mif_name, in_interior=in_interior, area=area, item_pickup_kinds=item_pickup_kinds, dungeon_floor=dungeon_floor, dungeon_floor_fresh=dungeon_floor_fresh, location_name=location_name, location_ref=location_ref, player_floor=player_floor, player_tile_x=player_tile_x, player_tile_y=player_tile_y, angle_deg=angle_deg, analyzer=analyzer, anchor=anchor, ext_store=get_store(), place_text=place_text, save_dir=_save_dir, wall_los_enabled=self._wall_los_enabled, reveal_all=bool(settings.get('cheat_enabled', False)) and bool(settings.get('cheat_reveal_map', False)), show_unexplored_floor=bool(settings.get('map_show_unexplored_floor', False)), center_on_player=bool(settings.get('map_center_on_player', True)), show_grid=bool(settings.get('map_show_grid', True)), wilderness_compact_view=bool(settings.get('wilderness_compact_view', False)), wild_distinguish_road=bool(settings.get('map_extended_display', True)) and bool(settings.get('wild_distinguish_road', True)), wild_show_edge=bool(settings.get('map_extended_display', True)) and bool(settings.get('wild_show_edge', True)), wild_distinguish_edge=bool(settings.get('map_extended_display', True)) and bool(settings.get('wild_distinguish_edge', True)), wild_show_crops=bool(settings.get('map_extended_display', True)) and bool(settings.get('wild_show_crops', True)), wild_show_all_entrances=bool(settings.get('map_extended_display', True)) and bool(settings.get('wild_show_all_entrances', True)), wild_show_static_flats=bool(settings.get('map_extended_display', True)) and bool(settings.get('wild_show_static_flats', True)))
        try:
            self._dispatcher.poll(ctx)
        except Exception:
            _log.exception('MapDispatcher.poll failed')
            return None
        result = self._dispatcher.get_poll_result(ctx)
        self.render_map_view(result.canvas, place_text=place_text, suppress_map=suppress_map, suppress_reason=suppress_reason)
        return result

    def render_map_view(self, view: CanvasData, place_text: Optional[str]=None, suppress_map: bool=False, suppress_reason: str='') -> None:
        if place_text is not None:
            self._place_label.setText(place_text)
        _cd = copy.copy(view)
        _cd.suppress_map = bool(suppress_map)
        _cd.suppress_reason = suppress_reason if suppress_map else ''
        self._current_view = _cd
        self._canvas.set_data(_cd)
        _w = None if _cd.walkable is None else _cd.walkable.shape
        _base_active = self._dispatcher.base_location.active_key()
        _base_suspended = self._dispatcher.base_location.suspended_key()
        _diag = (self._dispatcher.active_key(), _base_active, _base_suspended, _cd.map_key, _cd.cache_index, _cd.player_x, _cd.player_y, _w, _cd.suppress_map, _cd.suppress_reason, self.isVisible(), self._canvas.isVisible(), (self._canvas.width(), self._canvas.height()))
        if getattr(self, '_diag_prev', None) != _diag:
            self._diag_prev = _diag
            _log.log(_RECOG_LEVEL, 'tabmap[%s]: active=%s base_active=%s base_suspended=%s map_key=%r cache=#%s player=(%s,%s) walkable=%s suppress=%s reason=%r tab_visible=%s canvas_visible=%s canvas_size=%s', self._name, _diag[0], _base_active, _base_suspended, _cd.map_key, _cd.cache_index, _cd.player_x, _cd.player_y, _w, _cd.suppress_map, _cd.suppress_reason, _diag[10], _diag[11], _diag[12])

    def clear_map(self) -> None:
        try:
            self._current_view = CanvasData()
            self._canvas.set_data(CanvasData())
            self._canvas.setVisible(False)
            self._place_label.setVisible(False)
            self._facility_popup.setVisible(False)
        except (AttributeError, RuntimeError):
            pass

    def restore_map(self) -> None:
        try:
            self._canvas.setVisible(True)
            self._place_label.setVisible(True)
        except (AttributeError, RuntimeError):
            pass

    def set_display_active(self, active: bool) -> None:
        if active:
            self.restore_map()
        else:
            self.clear_map()
