from __future__ import annotations
import logging
from typing import Callable
_log = logging.getLogger('RTESArenaAssist')
IDLE = 'idle'
WAITING = 'waiting'
ASKED = 'asked'
NOT_NEEDED = 'not_needed'

class LocalpackRegenOffer:

    def __init__(self, *, stale: Callable[[], bool], ask: Callable[[], bool], run: Callable[[], bool]):
        self._stale = stale
        self._ask = ask
        self._run = run
        self.state = IDLE

    @property
    def finished(self) -> bool:
        return self.state in (ASKED, NOT_NEEDED)

    def start(self) -> bool:
        try:
            needed = bool(self._stale())
        except Exception:
            _log.warning('辞書の作り直しの要否を判定できませんでした', exc_info=True)
            needed = False
        self.state = WAITING if needed else NOT_NEEDED
        if needed:
            _log.warning('辞書の作り直しが要ります（ゲームにつながって採取できる時に確認を出します）')
        return needed

    def poll(self, analyzer, anchor) -> None:
        if self.state != WAITING:
            return
        if analyzer is None or not anchor:
            return
        self.state = ASKED
        try:
            if not self._stale():
                return
            if not self._ask():
                _log.warning('辞書の作り直しは選ばれませんでした（次の起動で再び確認します）')
                return
            ok = self._run()
        except Exception:
            _log.warning('辞書の作り直しに失敗しました（既存の辞書で継続）', exc_info=True)
            return
        if ok:
            _log.warning('辞書を作り直しました（ゲームから採取済み）')
        else:
            _log.warning('辞書の作り直しは完了しませんでした（既存の辞書で継続・次の起動で再び確認します）')
