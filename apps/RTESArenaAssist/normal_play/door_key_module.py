from __future__ import annotations
import logging
import assist_log
import assist_settings as settings
from door_keys import DISPLAY_MAP, NO_OVERLAY_KEYS, display_mode, map_orientation, overlay_keys, read_door_keys
_log = logging.getLogger('RTESArenaAssist')

class DoorKeyController:

    def __init__(self, window) -> None:
        self._window = window
        self._keys: tuple[int, ...] = ()
        self._last_logged = None
        self._last_map = None

    def reset(self) -> None:
        self._keys = ()
        self._last_logged = None
        self._push_map((), None)

    def _note(self, state) -> None:
        if state != self._last_logged:
            self._last_logged = state
            assist_log.recog(_log, 'door_keys: %s', state)

    @property
    def keys(self) -> tuple[int, ...]:
        return self._keys

    def poll(self, *, in_play: bool, loading: bool) -> tuple:
        window = self._window
        if not in_play:
            self._keys = ()
        elif not loading:
            keys = read_door_keys(getattr(window, '_analyzer', None), getattr(window, '_anchor', None))
            if keys is None:
                self._note('unreadable')
            else:
                self._keys = keys
                self._note(f'keys={list(keys)}')
        mode = display_mode(settings.get)
        if mode == DISPLAY_MAP:
            self._push_map(self._keys, map_orientation(settings.get))
        else:
            self._push_map((), None)
        return overlay_keys(mode, self._keys)

    def _push_map(self, keys: tuple[int, ...], orientation) -> None:
        state = (keys, orientation)
        if state == self._last_map:
            return
        self._last_map = state
        window = self._window
        tabs = [getattr(window, '_tab_map', None)]
        translate = getattr(window, '_tab_translate', None)
        if translate is not None:
            tabs += [translate.fallback_map_tab(), translate.combat_map_tab()]
        for tab in tabs:
            if tab is not None:
                tab.set_door_keys(keys, orientation)

def poll_door_keys(window, *, in_play: bool, loading: bool) -> tuple:
    controller = getattr(window, '_door_key_controller', None)
    if controller is None:
        controller = DoorKeyController(window)
        window._door_key_controller = controller
    try:
        return controller.poll(in_play=in_play, loading=loading)
    except Exception:
        _log.exception('door key poll failed')
        return NO_OVERLAY_KEYS

def reset_door_keys(window) -> None:
    controller = getattr(window, '_door_key_controller', None)
    if controller is not None:
        controller.reset()
__all__ = ['DoorKeyController', 'poll_door_keys', 'reset_door_keys']
