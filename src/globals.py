"""Apply every `src/en/` patch, in an order that matters.

This is the only place the fork's modules are wired in. Each `apply()` below is commented where its position
in the sequence is load-bearing, and the rest may be reordered freely.
"""

from PySide6.QtCore import QObject

from ok import Logger

logger = Logger.get_logger(__name__)


class Globals(QObject):

    def __init__(self, exit_event):
        super().__init__()
        # Everything English-only lives under src/en/ so upstream's files stay untouched.
        from src.ui.SponsorDialog import install_sponsor_dialog
        from src.en import (  # noqa: E501
            add_dish, android, battle, boss, chaos_entry, claims, cooking, craft_dish, dashboard, deck, delegate, desire, devices, dialogue, dice, dispatch, draft, end_home, enter, epiphany,
            equipment, etched_memory, events, farm_start, fates, forms, frame_log, game_language, gather, heal, hide_notice, kept_forms, log_text, loot_cards, meditation, memory_limit,
            monitors, navigation, new_equipment, obtain, observe, ocr_text, overrides, pauses, persona, picker, piles, pins, preserve, reobserve, remote, rest, rewards, storage_full,
            sections, stage_list, reason, route, shell, shop, shutdown, sortie_loop, stall, story, summary, tap_spread, task_list, templates, notify, stuck, unlocked_record, update_notes, upgrade_dish,
            upload, zero_system,
        )

        # Neither does anything outside a debug run, and nothing else depends on when they start.
        frame_log.apply()
        remote.apply()
        sections.apply()
        stage_list.apply()
        forms.apply()
        task_list.apply()
        kept_forms.apply()
        picker.apply()
        ocr_text.apply()
        # Before log_text, so its translation wraps this ordering and the keys arrive here already in English.
        dashboard.apply()
        log_text.apply()
        templates.apply()
        # These edit the mode handler lists, so they must run after the task modules are importable.
        navigation.apply()
        route.apply()
        # Ahead of pins, so the pinned-card wrappers sit outside this one and every page it ranks is already narrowed to the pinned cards.
        epiphany.apply()
        events.apply()
        farm_start.apply()
        fates.apply()
        enter.apply()
        pins.apply()
        deck.apply()
        desire.apply()
        etched_memory.apply()
        reobserve.apply()
        zero_system.apply()
        persona.apply()
        dice.apply()
        draft.apply()
        sortie_loop.apply()
        boss.apply()
        reason.apply()
        loot_cards.apply()
        heal.apply()
        delegate.apply()
        chaos_entry.apply()
        cooking.apply()
        gather.apply()
        craft_dish.apply()
        add_dish.apply()
        dispatch.apply()
        preserve.apply()
        upgrade_dish.apply()
        end_home.apply()
        equipment.apply()
        new_equipment.apply()
        # After equipment: both read on the capture's close tap, and the gear has to be read before the deck read leaves the Combatants tab.
        piles.apply()
        # Anything wrapping a handler in `rewards.FILLED_IN` goes before rewards, which renames the
        # list entry it builds - after that rename, a later wrapper looking for the original name finds
        # nothing. Order does not otherwise matter: `handlers.wrap` composes rather than replaces.
        shop.apply()
        rewards.apply()
        # Before battle and observe: both take the battle Auto check story.py wraps and build on it under another name.
        story.apply()
        battle.apply()
        observe.apply()
        dialogue.apply()
        overrides.apply()
        game_language.apply()
        upload.apply()
        notify.apply()
        stuck.apply()
        stall.apply()
        rest.apply()
        meditation.apply()
        obtain.apply()
        # After the modules wrapping the same handlers, so their own waits are inside the cap too.
        pauses.apply()
        hide_notice.apply()
        unlocked_record.apply()
        memory_limit.apply()
        storage_full.apply()
        summary.apply()
        shutdown.apply()
        devices.apply()
        android.apply()
        tap_spread.apply()
        monitors.apply()
        # Last of the handler-list edits, so it wraps the lists every other module has finished shaping.
        claims.apply()
        # Re-shapes the task lists, so it hooks the window rather than the tasks.
        shell.apply()
        update_notes.apply()
        install_sponsor_dialog()
