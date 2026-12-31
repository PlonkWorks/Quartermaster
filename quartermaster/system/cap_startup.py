"""Restore an explicitly remembered cap before any header device is acquired.

The durable preference is a privileged owner's decision, not hardware detection.
Only the installed app can hand off to that owner; a failed attempt is shown once
and leaves header use blocked while the display and independent USB remain usable.
"""
from pathlib import Path

from quartermaster.system.language import message as ui_message

_startup_failure = ''
OWNED = ui_message('The selected cap owns the header. Use Switch cap for Scout or LoRa; other header modes need separate setup.')


def owns_header():
    """Durable and current-boot owners both retain their claim until released."""
    from quartermaster.system import cap_preference_state, cap_runtime_state
    return cap_preference_state.status() is not None or cap_runtime_state.status() is not None


def setting_reason(key, value):
    """Reject an incompatible preference before any settings or mux writes."""
    allowed = {'top_board': ('standard',), 'top_module': ('none', ''), 'top_usb': (False,),
               'top_port': ('gps',), 'top_connector_mode': ('auto',)}
    if key in allowed and value not in allowed[key] and owns_header():
        return OWNED
    return ''


def configuration_reason(cfg):
    """External settings edits also cannot override a remembered owner."""
    if not owns_header():
        return ''
    for key, default in (('top_board', 'standard'), ('top_module', 'none'), ('top_usb', False),
                         ('top_port', 'gps'), ('top_connector_mode', 'auto')):
        if setting_reason(key, cfg.get(key, default)):
            return ui_message('Saved header settings conflict with the remembered cap. Header use is paused; review Switch cap and Top connector.')
    from quartermaster.nodes import scout_route
    current = scout_route.boot_id()
    for key in ('top_connector_after_boot', 'top_connector_uart_after_boot'):
        value = cfg.get(key, '')
        if value and (not scout_route.valid_boot(value) or value == current):
            return ui_message('A saved connector change conflicts with the remembered cap. Header use is paused; review its settings.')
    return ''


def header_reason(*, root=Path('/'), owner=0):
    """Return a passive startup blocker; never opens devices or runs a helper."""
    from quartermaster.system import cap_preference_state
    value = cap_preference_state.status(root=root, owner=owner)
    if value is not None and (value.get('blocked') or value.get('startup_restore_needed') or
                              value.get('preference_pending')):
        return value.get('preference_reason') or ui_message(
            'Remembered cap ownership is not ready. Open Switch cap to check it.')
    return _startup_failure if Path(root) == Path('/') else ''


def begin(*, probe=False, cfg=None):
    """One pre-device handoff per app launch, including the probe entry point."""
    global _startup_failure
    from quartermaster.system import cap_preference_state, cap_profile_client as client
    _startup_failure = configuration_reason(cfg) if cfg is not None else ''
    if _startup_failure:
        return _startup_failure
    value = cap_preference_state.status()
    if value is None:
        return ''
    # A wrapper result belongs to the immediately preceding attempted operation.
    # Even an invalid result suppresses retry: a timeout is not proof of failure.
    previous = client.pending_notice()
    if value.get('startup_restore_needed') and previous is None:
        try:
            client.handoff(action='restore', probe=probe)
        except OSError:
            pass
        _startup_failure = ui_message('Remembered cap could not start. Header use is paused; open Switch cap.')
    elif previous is not None and (previous.get('blocked') or previous.get('outcome_uncertain')):
        _startup_failure = previous.get('reason') or ui_message(
            'Cap startup was interrupted. Header use is paused; open Switch cap.')
    return header_reason()
