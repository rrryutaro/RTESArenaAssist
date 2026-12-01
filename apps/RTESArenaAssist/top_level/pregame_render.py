from __future__ import annotations
import logging
import time
_log = logging.getLogger('pregame_render')

def _now() -> float:
    return time.monotonic()

def show_startup_intro(w, img_name: str) -> None:
    from intro_texts import STARTUP_PAGE_IDS, STARTUP_PAGE_ORDER, source_text, display_text
    page_id = STARTUP_PAGE_IDS.get(img_name)
    slide_en = source_text(page_id)
    slide_ja = display_text(page_id)
    all_en = '\n'.join((s for i in STARTUP_PAGE_ORDER if (s := source_text(i))))
    all_ja = '\n'.join((s for i in STARTUP_PAGE_ORDER if (s := display_text(i))))
    if not getattr(w, '_startup_intro_prewarmed', False):
        from tts_prewarm import prewarm_fixed_sequence
        prewarm_fixed_sequence(w, [all_ja], '_startup_intro_prewarmed')
    _enter_opening_page(w, img_name)
    w._set_chargen_ui_state(True)
    w._ui_router.update_translation('pregame_startup_intro', slide_en, slide_ja, **_intro_page_args(w, all_en, all_ja, layout_attr='_startup_layout_pushed', speech_attr='_startup_intro_speech_declared'))

def _intro_page_args(w, all_en: str, all_ja: str, *, layout_attr: str, speech_attr: str) -> dict:
    args: dict = {}
    if not getattr(w, speech_attr, False):
        args.update(speech_role='situation', speech_text=all_ja)
        setattr(w, speech_attr, True)
    if not getattr(w, layout_attr) and w._layout_translate_panel is not None:
        args.update(panel_en=all_en, panel_ja=all_ja)
        setattr(w, layout_attr, True)
    else:
        args.update(update_panel=False)
    return args

def _startup_last_page_img() -> str:
    from intro_texts import STARTUP_PAGE_IDS, STARTUP_PAGE_ORDER
    last = STARTUP_PAGE_ORDER[-1]
    return next((img for img, page_id in STARTUP_PAGE_IDS.items() if page_id == last))
_STARTUP_INTRO_OWNER = 'pregame_startup_intro'
_STARTUP_AUTO_ADVANCE_MIN_SEC = 20.0
_KEY_CANDIDATE_OFFSETS = (44108, 44212)

def _read_key_candidates(w):
    try:
        return tuple((w._analyzer.read_bytes(w._anchor + off, 1)[0] for off in _KEY_CANDIDATE_OFFSETS))
    except Exception:
        return None

def _fmt_keys(keys) -> str:
    if keys is None:
        return '-'
    return '/'.join((f'0x{v:02X}' for v in keys))

def _enter_opening_page(w, img_name: str) -> None:
    _leave_opening_page(w, img_name)
    w._startup_page_entry = (img_name, _now(), _read_key_candidates(w))

def _leave_opening_page(w, next_img: str):
    entry = getattr(w, '_startup_page_entry', None)
    w._startup_page_entry = None
    if not entry:
        return None
    page, t0, keys_in = entry
    stay = _now() - t0
    from assist_log import recog
    recog(_log, f'opening page: {page} -> {next_img} stay={stay:.1f}s keys(+0xAC4C/+0xACB4) in={_fmt_keys(keys_in)} out={_fmt_keys(_read_key_candidates(w))}')
    return (page, stay)

def _opening_ran_to_end(prev_img: str, left) -> bool:
    if prev_img != _startup_last_page_img() or not left:
        return False
    page, stay = left
    return page == prev_img and stay >= _STARTUP_AUTO_ADVANCE_MIN_SEC

def _startup_intro_still_speaking(w) -> bool:
    try:
        return bool(w._tts.is_speaking(_STARTUP_INTRO_OWNER))
    except AttributeError:
        return False

def show_menu_screen(w, prev_img: str='') -> None:
    try:
        w._chargen._reset_chargen_state_for_restart(reason='title screen entered (MENU.IMG)')
    except (AttributeError, RuntimeError) as exc:
        _log.debug('chargen reset on MENU.IMG skipped: %s', exc)
    from screen_img_signals import MAIN_MENU_IMG
    left = _leave_opening_page(w, MAIN_MENU_IMG)
    if _opening_ran_to_end(prev_img, left) and _startup_intro_still_speaking(w):
        w._pregame_menu_pending = True
        from assist_log import recog
        recog(_log, 'title menu waits for the opening speech to end')
        return
    _render_menu(w)

def poll_pending_menu(w) -> None:
    if not getattr(w, '_pregame_menu_pending', False):
        return
    if _startup_intro_still_speaking(w):
        return
    w._pregame_menu_pending = False
    _render_menu(w)

def leave_pending_menu(w) -> None:
    if not getattr(w, '_pregame_menu_pending', False):
        return
    w._pregame_menu_pending = False
    try:
        w._ui_router.notify_display_context_ended(_STARTUP_INTRO_OWNER)
    except AttributeError:
        pass

def _render_menu(w) -> None:
    from intro_texts import MENU_ITEM_IDS, source_text, display_text
    main_en_parts = [f'{source_text(nid)}  — {source_text(did)}' for nid, did in MENU_ITEM_IDS]
    main_ja_parts = [f'{display_text(nid)}  — {display_text(did)}' for nid, did in MENU_ITEM_IDS]
    main_en = '\n'.join(main_en_parts)
    main_ja = '\n'.join(main_ja_parts)
    layout_en = '\n'.join((source_text(nid) for nid, _did in MENU_ITEM_IDS))
    layout_ja = '\n'.join((display_text(nid) for nid, _did in MENU_ITEM_IDS))
    w._set_chargen_ui_state(True)
    w._ui_router.update_translation('pregame_menu', main_en, main_ja, panel_en=layout_en, panel_ja=layout_ja)

def show_load_screen(w) -> None:
    import save_manager as sm
    import save_reader as sr
    import assist_settings as settings
    game_dir = settings.get('save_dir', '')
    slot_data: list[dict] = []
    if game_dir:
        backup_dir = settings.get('backup_dir', '') or sm.default_backup_dir()
        try:
            notes = sm.load_slot_notes(backup_dir)
        except Exception:
            notes = {}
        for slot in sm.list_slots(game_dir):
            try:
                info = sr.read_slot_info(game_dir, slot)
            except Exception:
                info = {'slot': slot, 'save_name': None, 'modified': None}
            slot_data.append({'slot': info.get('slot', slot), 'save_name': info.get('save_name') or '', 'note_label': notes.get(str(slot), {}).get('name', ''), 'modified': info.get('modified') or ''})
    w._set_chargen_ui_state(True)
    try:
        w._ui_router.update_load_screen_slots('load_screen', slot_data)
    except AttributeError:
        pass

def show_newgame_slide(w, img_name: str) -> None:
    from intro_texts import NEWGAME_SLIDE_IDS, NEWGAME_SLIDE_ORDER, source_text, display_text
    key = img_name.replace('.IMG', '')
    slide_id = NEWGAME_SLIDE_IDS.get(key)
    slide_en = source_text(slide_id)
    slide_ja = display_text(slide_id)
    all_en = '\n'.join((s for i in NEWGAME_SLIDE_ORDER if (s := source_text(i))))
    all_ja = '\n'.join((s for i in NEWGAME_SLIDE_ORDER if (s := display_text(i))))
    if not getattr(w, '_newgame_intro_prewarmed', False):
        from tts_prewarm import prewarm_fixed_sequence
        prewarm_fixed_sequence(w, [all_ja], '_newgame_intro_prewarmed')
    w._set_chargen_ui_state(True)
    w._ui_router.update_translation('pregame_newgame_slide', slide_en, slide_ja, **_intro_page_args(w, all_en, all_ja, layout_attr='_newgame_layout_pushed', speech_attr='_newgame_intro_speech_declared'))
__all__ = ['show_startup_intro', 'show_menu_screen', 'poll_pending_menu', 'leave_pending_menu', 'show_load_screen', 'show_newgame_slide']
