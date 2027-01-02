"""Native 640x480 landscape UI for the ``whisplay`` touch profile.

Sibling of :mod:`quartermaster.ui.square`'s ``SquareUI``. The landscape screens' own
``render()`` methods are hard-wired to the module-global ``gfx.W, gfx.H = 320, 170`` and
cannot draw into a larger canvas, so this class reimplements the layout at the panel's
native 640x480, reusing the same widget vocabulary (``rows``/``listing``/``paragraph``/
``details``) the screens already speak. Touch is an additive event; the keyboard
``handle(key, app)`` path is untouched and other profiles never build a ``LandscapeUI``.
"""

from PIL import Image

from quartermaster.system.language import join_messages, message as ui_message
from quartermaster.ui import icons, screens
from quartermaster.ui.gfx import (AMBER, CYAN, FAINT, GOLD, GOLD_INK, GREEN, LINE, MUTED, RED, SURFACE, SURFACE_2, TEXT, ago, Canvas, clock, font,
                                  H as PANEL_LOGICAL_H, W as PANEL_LOGICAL_W)
from quartermaster.ui.wifi_text import network_title, radio_details
from quartermaster.ui.keys import Key
from quartermaster.ui.screens.base import WHITE
# Core bespoke screens that the `screens` package does not re-export (top-level ui modules):
from quartermaster.ui.fox_screen import FoxHunt, FoxMap
from quartermaster.ui.recon_screens import DriveAlerts, Finder as ReconFinder, Recon
from quartermaster.ui.screens.system_clock import SystemClock
from quartermaster.ui.sky_screens import AircraftList, AircraftRoute, Captures, far, feet, knots, state_words


class LandscapeUI:
    """Lay the app out at native 640x480 and own the shared row geometry (draw + hit-test)."""

    def __init__(self, size=640, height=480):
        self.size = size            # panel width (logical landscape)
        self.height = height        # panel height
        self.top = 40               # first row y — below the native-2x status bar
        self.bottom = height - 40   # last usable y — above the pinned footer
        self.row = 30               # 2x the Cardputer list row; tuned on glass (HIL)
        self.edge = 8               # list left/right inset (right inset = scrollbar gutter)
        self.body = font("ui", 22)
        self.small = font("ui", 18)
        self.bold = font("bold", 22)
        self.screen = None
        self.top_row = 0            # scroll offset, in whole entries
        self._footer_buttons = []   # (key, rect) of each drawn footer button
        self.last_banner_box = None  # (x0,y0,x1,y1) of the alert/toast notice last drawn, or None
        self._row_total = 0         # entries the last rows() draw was given (for scroll clamp)
        self._row_start = self.top  # y of the first drawn row, recorded by rows()
        self._rows_drawn = self.visible_count()  # rows the last draw painted (hit-test bound)
        self._armed_row = None      # entry index a long-press armed for swipe-delete, or None
        self._armed_entry = None    # the drawn entry the long-press grabbed (identity, survives reorders)
        self._armed_dx = 0          # live horizontal offset of the armed row (for the reveal)
        self._drawn = []            # the entries rows() last painted, for arm-time identity capture
        self._drawn_from = 0        # absolute index of _drawn[0]
        self._scroll_accum = 0      # sub-row drag pixels carried between samples
        self._confirm_buttons = []  # (choice, rect) of each drawn Confirm button (hit-test bound)
        self._confirm_card = None   # the centered Confirm dialog-card rect, or None
        self.last_path = None       # which render path ran last (for tests/diagnostics)

    def _forget_rows(self):
        """Drop the recorded list geometry so a frame that draws no list is un-tappable."""
        self._row_total = 0
        self._row_start = self.top
        self._rows_drawn = 0
        self._drawn = []
        self._confirm_buttons = []
        self._confirm_card = None

    def sync(self, screen):
        """Reset per-screen state when the screen changes (mirrors SquareUI.sync)."""
        if screen is not self.screen:
            self.screen = screen
            self.top_row = 0
            self._forget_rows()
            self._armed_row, self._armed_entry, self._armed_dx = None, None, 0
            self._scroll_accum = 0

    def visible_count(self):
        """How many rows fit between ``top`` and ``bottom`` at ``row`` height."""
        return (self.bottom - self.top) // self.row

    def row_rect(self, i):
        """Pixel box ``(x0, y0, x1, y1)`` of the i-th *visible* row (0-based from the scroll top)."""
        y0 = self.top + i * self.row
        return (self.edge, y0, self.size - self.edge, y0 + self.row)

    def row_at(self, x, y):
        """Entry index under a point, accounting for scroll; ``None`` off the list.

        Hit-tests against the geometry the last ``rows()`` draw actually painted
        (``_row_start``, ``_rows_drawn``), not the nominal full-panel band — so a point
        above the first drawn row, past the last drawn row (e.g. in a detail band), in the
        left inset or the right scrollbar gutter, or on a frame that drew no list, is
        ``None``. A freshly built ``LandscapeUI`` defaults to the full-panel geometry.
        """
        if y < self._row_start:
            return None
        if x < self.edge or x >= self.size - self.edge:
            return None
        offset = (y - self._row_start) // self.row
        if offset >= self._rows_drawn:
            return None
        return self.top_row + offset

    # --- chrome: tappable footer + BACK ------------------------------------

    def back_rect(self):
        """The persistent top-left BACK target (lives in the status-bar band)."""
        return (4, 6, 60, 34)

    def back_at(self, x, y):
        x0, y0, x1, y1 = self.back_rect()
        return x0 <= x <= x1 and y0 <= y <= y1

    # Hint labels that are not already a key name, mapped to the key a footer tap must send.
    # "Tab" cycles a single control (Logs type, AircraftList order, Wardrive live filter) — without
    # this entry the drawn footer button is inert on a touch-only device. (Two-key hints like "F/X"
    # and "Z/C" stay keyboard-only: one tap cannot express prev/next — tracked for a touch affordance.)
    FOOTER_KEYS = {"OK": "ENTER", "Esc": "ESC", "Space": "SPACE", "Tab": "TAB"}

    def footer(self, c, app, screen):
        """Draw each hint verb as a tappable keycap button pinned to the bottom band.

        Returns (and records) the ``(key, rect)`` of every button drawn — one source for
        both the draw above and ``footer_at`` below. Buttons that would overflow the panel
        width are dropped, never clipped.
        """
        y0 = self.bottom
        c.rect((0, y0, self.size, self.height), fill=SURFACE)
        c.line((0, y0, self.size, y0), fill=LINE)
        cy = (y0 + self.height) // 2
        key_face, label_face = font("monob", 16), self.small
        buttons, x = [], self.edge
        for key, label in screen.hints(app):
            cap = int(c.text_width(key, key_face)) + 14
            lab = int(c.text_width(label, label_face)) + 8
            if x + cap + lab > self.size - self.edge:
                break
            c.rect((x, cy - 14, x + cap, cy + 14), fill=SURFACE_2, outline=LINE, radius=4)
            c.put((x + cap / 2, cy), key, key_face, TEXT, "mm")
            c.put((x + cap + 4, cy), label, label_face, MUTED, "lm")
            buttons.append((key, (x, cy - 14, x + cap + lab, cy + 14)))
            x += cap + lab + 10
        self._footer_buttons = buttons
        return buttons

    def footer_at(self, x, y):
        """The hint key of the footer button under a point, or ``None``."""
        for key, (x0, y0, x1, y1) in self._footer_buttons:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return key
        return None

    # --- list widgets (SquareUI-compatible signatures) ---------------------

    def scroll_by(self, dy, count):
        """Advance the scroll from a drag delta and clamp.

        Standard touch model: a finger moving up (``dy < 0``) reveals later rows, so
        ``top_row`` grows. ``count`` is the total number of entries. Real evdev deltas are a
        few pixels per sample — far less than a row — so pixels accumulate and the sub-row
        remainder carries between samples; otherwise a floor-divide drops every sample to zero
        and the list never scrolls on glass.
        """
        limit = max(0, count - self.visible_count())
        self._scroll_accum += -dy
        moved = int(self._scroll_accum / self.row)   # truncate toward zero, keep the remainder
        if moved:
            self._scroll_accum -= moved * self.row
            self.top_row = max(0, min(self.top_row + moved, limit))

    def rows(self, c, entries, selected=None, start=None, bottom=None):
        """Draw the visible slice of ``entries`` (str or ``(label, value, tint)``).

        Faithful 2x Cardputer row style; a scrollbar when the list overflows the region.
        No resting cursor (``selected`` is accepted for signature-compatibility and does
        not draw a highlight — touch acts directly). Returns the entries drawn.
        """
        top = self.top if start is None else start
        end = self.bottom if bottom is None else bottom
        count = max(1, (end - top) // self.row)
        self._row_total = len(entries)
        self._row_start = top
        self.top_row = max(0, min(self.top_row, max(0, len(entries) - count)))
        if self._armed_entry is not None:
            # Follow the grabbed entry across list changes (a background refresh may reorder or
            # drop it): re-bind _armed_row to where that entry is now, or disarm if it is gone.
            self._armed_row = next((k for k, e in enumerate(entries) if e == self._armed_entry), None)
        drawn = []
        for vis, i in enumerate(range(self.top_row, min(self.top_row + count, len(entries)))):
            entry = entries[i]
            name, value, tint = (entry, "", MUTED) if isinstance(entry, str) else entry
            y = top + vis * self.row
            off = 0
            if self._armed_row is not None and (self.top_row + vis) == self._armed_row:
                # Swipe-to-delete: a red trash sits under the row; the row slides left over it.
                c.rect((self.edge, y, self.size - self.edge, y + self.row), fill=RED, radius=6)
                c.text_right(self.size - self.edge - 10, y + (self.row - self.small.size) // 2,
                             ui_message("Delete"), self.small, TEXT)
                off = max(-(self.size - 2 * self.edge), min(0, self._armed_dx))
                c.rect((self.edge + off, y, self.size - self.edge + off, y + self.row), fill=SURFACE, radius=6)
            room = self.size - 2 * self.edge - 12
            if value:
                value = str(value)
                c.text_right(self.size - self.edge - 8 + off, y + (self.row - self.small.size) // 2, value,
                             self.small, tint)
                room -= int(c.text_width(value, self.small)) + 8
            c.text((self.edge + 8 + off, y + (self.row - self.body.size) // 2), name, self.body, TEXT, width=room)
            drawn.append(entry)
        self._rows_drawn = len(drawn)
        self._drawn = drawn
        self._drawn_from = self.top_row
        if len(entries) > count:
            self._scrollbar(c, len(entries), count, top)
        return drawn

    def _scrollbar(self, c, total, count, top):
        x = self.size - self.edge + 1
        y0, y1 = top, top + count * self.row
        c.line((x, y0, x, y1), fill=LINE)
        span = y1 - y0
        height = max(12, span * count // total)
        y = y0 + (span - height) * self.top_row // max(1, total - count)
        c.rect((x - 2, y, x + 1, y + height), fill=MUTED, radius=1)

    def paragraph(self, c, text, y, color=TEXT, end=None, face=None, offset=0):
        """A wrapped text block; returns the next y."""
        face = face or self.body
        line_h = face.size + 4
        end = self.bottom if end is None else end
        lines = c.wrap(str(text), self.size - 2 * self.edge, face)
        visible = max(1, (end - y) // line_h)
        first = min(offset, max(0, len(lines) - visible))
        for line in lines[first:first + visible]:
            c.text((self.edge, y), line, face, color)
            y += line_h
        return y

    def listing(self, c, entries, selected, note="", tint=FAINT):
        """A list with a one/two-line detail band about the selected row under it."""
        band = 0
        if note:
            band = min(2, len(c.wrap(note, self.size - 2 * self.edge, self.small))) * (self.small.size + 4) + 6
        drawn = self.rows(c, entries, selected, bottom=self.bottom - band)
        if note:
            self.paragraph(c, note, self.bottom - band + 3, color=tint, face=self.small)
        return drawn

    def empty_state(self, c, title, detail):
        """What an empty list says."""
        c.empty = (title, detail)
        y = self.paragraph(c, title, self.top + 8, color=TEXT, face=self.bold)
        self.paragraph(c, detail, y + 4, color=MUTED, face=self.small)

    # --- chrome heading + the k/v details widget ---------------------------

    def heading(self, c, app, screen):
        """The native-640 status bar: BACK target top-left, title, battery right."""
        c.rect((0, 0, self.size, self.top - 1), fill=SURFACE)
        c.line((0, self.top - 1, self.size, self.top - 1), fill=LINE)
        bx0, by0, bx1, by1 = self.back_rect()
        c.rect((bx0, by0, bx1, by1), fill=SURFACE_2, outline=LINE, radius=4)
        c.put(((bx0 + bx1) / 2, (by0 + by1) / 2), "\u2039", self.bold, TEXT, "mm")
        title = getattr(screen, "title", "") or "Quartermaster"
        c.text((bx1 + 10, (self.top - self.bold.size) // 2), title, self.bold, GOLD, width=self.size - bx1 - 80)
        battery = getattr(getattr(app, "hw", None), "battery", None)
        if battery:
            c.text_right(self.size - 8, (self.top - self.small.size) // 2, "%d%%" % battery.get("percent", 0),
                         self.small, MUTED)

    def details(self, c, app, screen, *, scrollbar=False):
        """The one k/v-list widget for every Details subclass: label + value per row."""
        entries = []
        for label, value, *rest in screen.rows(app):
            color = rest[0] if rest else TEXT
            entries.append((str(label), str(value), color))
        return self.rows(c, entries)

    # --- Home tile grid ----------------------------------------------------

    HOME_COLUMNS = 4
    HOME_BAND = 150             # px reserved below the grid (out of scope for 2a)
    HOME_GAP = 8

    def home_tiles(self):
        """The 8 Home tile rects: a 4-wide grid anchored under the status bar, band below."""
        cols, gap = self.HOME_COLUMNS, self.HOME_GAP
        tw = (self.size - 2 * self.edge - gap * (cols - 1)) // cols
        th = (self.bottom - self.HOME_BAND - self.top - gap) // 2
        rects = []
        for i in range(8):
            x = self.edge + (i % cols) * (tw + gap)
            y = self.top + (i // cols) * (th + gap)
            rects.append((x, y, x + tw, y + th))
        return rects

    def home_tile_at(self, x, y):
        """The Home tile index under a point, or ``None``. Fixed geometry — always 8 tiles."""
        for i, (x0, y0, x1, y1) in enumerate(self.home_tiles()):
            if x0 <= x <= x1 and y0 <= y <= y1:
                return i
        return None

    def home(self, c, app, screen):
        """Faithful 2x of home.py's tile grid; no resting cursor (touch acts directly)."""
        letter_face = font("monob", 16)
        label_face, sub_face = self.bold, font("mono", 16)
        for i, (x0, y0, x1, y1) in enumerate(self.home_tiles()):
            letter, label, icon = screen.TILES[i]
            text, color = screen.subtitle(label, app)
            live = (label == "Wardrive" and app.wardriving) or (label == "Recon" and app.recon_running)
            c.rect((x0, y0, x1, y1), fill=SURFACE, outline=LINE, radius=10)
            size = 52 if icon == "node" else 36
            inset = 14
            icons.draw(c, "record" if live and label == "Wardrive" else icon, x0 + inset, y0 + inset, size,
                       color if live else TEXT)
            c.text((x1 - 12, y0 + 10), letter, letter_face, FAINT, anchor="ra")
            face = label_face if c.text_width(label, label_face) <= (x1 - x0) - 20 else self.small
            c.ui_text((x0 + 14, y0 + 62), label, face, TEXT, width=(x1 - x0) - 20)
            c.ui_text((x0 + 14, y0 + 90), text, sub_face, color, width=(x1 - x0) - 20)

    # --- Settings list -----------------------------------------------------

    def settings(self, c, app, screen):
        """The settings list at 640 via the shared rows + a detail band for the selected row.

        Section-header rows (``key is None``) render as gold labels with no value; the
        selected row's help text fills the band. No resting cursor (touch acts directly).
        """
        screen.skip_headers(1)
        entries = []
        for key, label, choices, _ in screen.items:
            entries.append((label, "" if key is None else str(screen.value(app, key)),
                            GOLD if key is None else MUTED))
        sel_key, _, _, help_text = screen.items[screen.index]
        self.listing(c, entries, screen.index, note=help_text if sel_key is not None else "")

    # --- Phase 2c: core bespoke screen layouts -----------------------------
    # Group A: a scrollable list via the shared rows() + a small bespoke detail band about the
    # selected row. Faithful to each screen's landscape render()/docs/screens shot. Tap-to-open
    # and drag-scroll are inherited from the generic touch() path; delete screens keep swipe-delete.

    def logs(self, c, app, screen):
        """Every log, with the selected one's tag / size / upload-state band beneath (faithful to logs.png)."""
        files = screen.files(app)
        if not files:
            self.empty_state(c, *screen.empty_words())
            return
        screen.clamp(len(files), screen.VISIBLE)
        band = self.row
        self.rows(c, [screens.when(f["epoch"]) for f in files], screen.index, bottom=self.bottom - band)
        active = files[screen.index]
        y = self.bottom - band + (band - self.small.size) // 2
        tag, color = (("REC", RED) if active["active"] else ("AIR", GOLD) if active.get("aircraft")
                      else ("MESH", CYAN) if active.get("mesh") else ("LOCAL", AMBER) if active.get("local")
                      else ("", GOLD))
        x = self.edge
        if tag:
            x += c.text((x, y), tag, self.small, color) + 10
        x += c.text((x, y), screens.size_text(active["size"]), self.small, GOLD) + 10
        if not active["active"]:
            marks = app.uploader.marks(active["name"], app.accounts()).values()
            if "rejected" in marks:
                c.text((x, y), ui_message("refused"), self.small, RED)
            elif "waiting" in marks:
                c.text((x, y), ui_message("waiting"), self.small, AMBER)

    def keys(self, c, app, screen):
        """The phone-setup row + each upload key (masked), with a two-line band about the selected row."""
        from quartermaster.online import accounts
        from quartermaster.ui.screens.uploads import FIELD_SERVICE, test_line
        saved = app.accounts()
        entries = [(ui_message("Set up from a phone or PC"), ui_message("Easiest  \u203a"), GOLD)]
        for field, label, _ in accounts.FIELDS:
            value = saved.get(field, "")
            entries.append((label, accounts.masked(value) if value else ui_message("Not set"),
                            GREEN if value else FAINT))
        band = 2 * (self.small.size + 4) + 6
        self.rows(c, entries, screen.index, bottom=self.bottom - band)
        y = self.bottom - band + 4
        if screen.index == 0:
            c.text((self.edge, y), ui_message("Scan a QR code, then paste all your keys in a web page."),
                   self.small, MUTED, width=self.size - 2 * self.edge)
        else:
            field, _, where = accounts.FIELDS[screen.index - 1]
            c.text((self.edge, y), ui_message("Find it at ") + where, self.small, MUTED,
                   width=self.size - 2 * self.edge)
            line = test_line(app, FIELD_SERVICE[field])
            text, color = line or (ui_message("Press T to check that the key works."), FAINT)
            c.text((self.edge, y + self.small.size + 4), text, self.small, color, width=self.size - 2 * self.edge)

    def captures(self, c, app, screen):
        """Saved local track/frame files, with the selected one's size + kind band (faithful to aircraft-captures.png)."""
        entries = screen.entries()
        if not entries:
            self.empty_state(c, ui_message("No captures saved yet"),
                             ui_message("These are local track/frame files. U opens saved wardrive aircraft logs for upload."))
            return
        screen.clamp(len(entries), screen.VISIBLE)
        band = self.row
        self.rows(c, [screens.when(e["epoch"]) for e in entries], screen.index, bottom=self.bottom - band)
        entry = entries[screen.index]
        y = self.bottom - band + (band - self.small.size) // 2
        c.text((self.edge, y), "%s  %s" % (screens.size_text(entry["size"]), screen.kinds(entry)),
               self.small, GOLD, width=self.size - 2 * self.edge)

    def aircraft(self, c, app, screen):
        """Aircraft heard, nearest/latest first; tap one to open it. The Cardputer's per-row
        columns (altitude, speed, distance, age) can't ride the shared single-value row, so the
        selected aircraft's numbers move to a band below (see Ruling in the plan ledger)."""
        screen.notice(app)
        status, rows = screen.viewer.status(), screen.rows(app)
        if not rows:
            self.empty_state(c, *state_words(status))
            return
        band = 2 * (self.small.size + 4) + 6
        entries = [(seen.name, far(km, angle), GOLD if km is not None else FAINT)
                   for seen, km, angle in rows]
        self.rows(c, entries, screen.index, bottom=self.bottom - band)
        seen, km, angle = rows[screen.index]
        y = self.bottom - band + 3
        c.text((self.edge, y), "%s   %s" % (feet(seen.altitude), knots(seen.gs)), self.small, TEXT,
               width=self.size - 2 * self.edge)
        c.text((self.edge, y + self.small.size + 4), far(km, angle), self.small,
               GOLD if km is not None else FAINT)
        c.text_right(self.size - self.edge, y + self.small.size + 4, ago(screen.viewer.mono() - seen.last),
                     self.small, MUTED)

    def summary(self, c, app, screen):
        """Wardrive end card: the counts and where it saved (k/v rows), then one line on where
        the log goes next. Read-only — it draws no list, so BACK and the footer verbs (W new
        drive, L logs, U upload) are the only taps; a body tap hits nothing."""
        s = screen.s
        rows = screen.rows()
        saved_label = ui_message("Saved as")
        step = min(self.row, max(self.small.size + 8, (self.bottom - self.top - 44) // max(1, len(rows))))
        inset = (step - self.small.size) // 2
        y = self.top + 4
        if s["failed"]:
            y = self.paragraph(c, s["failed"], y, color=RED, face=self.small) + 2
        for label, value in rows:
            c.text((self.edge, y + inset), label, self.small, MUTED)
            color = TEXT if label != saved_label or screen.saved else AMBER
            c.text_right(self.size - self.edge, y + inset, str(value), self.small, color)
            c.line((self.edge, y + step - 1, self.size - self.edge, y + step - 1), fill=LINE)
            y += step
        if s["failed"]:
            return
        text, color = screen.sentence(app)
        self.paragraph(c, text, y + 6, color=color, face=self.small)

    def recon(self, c, app, screen):
        """Recon: before start, the config card; running, the four counts then the flagged/all
        device list (tap one for its detail). Faithful to recon.png; Group-A shared rows() (not
        the screen's handheld layout, whose screen.top scroll + self-drawn geometry don't fit the
        shared ui.top_row touch model). Recon.touch() sets `chosen` (Recon.keep re-syncs index)."""
        from quartermaster.ui.recon_screens import device_title, fmt_rssi
        app.recon.unseen_alerts = 0
        r = app.recon
        if not app.recon_running:
            screen.chosen, screen.devices, screen.listed = None, [], False
            y = self.top + 4
            for label, value, color in screen.ready_rows(app, compact=True):
                c.text((self.edge, y), label, self.small, MUTED)
                for line in c.wrap(str(value), self.size - 104, self.small):
                    c.text((96, y), line, self.small, color)
                    y += self.small.size + 3
                y += 5
            return
        summary = r.summary()
        tiles = [(ui_message("FLAGGED"), summary["flagged"], AMBER if summary["flagged"] else TEXT),
                 (ui_message("STRONG"), summary["strong"], RED if summary["strong"] else TEXT),
                 ("Wi-Fi", summary["wifi"], GOLD), (ui_message("Bluetooth"), summary["ble"], CYAN)]
        gap, ty = 6, self.top + 2
        tw = (self.size - 2 * self.edge - 3 * gap) // 4
        for i, (label, value, color) in enumerate(tiles):
            x = self.edge + i * (tw + gap)
            c.rect((x, ty, x + tw, ty + 52), fill=SURFACE, radius=6)
            c.text((x + 6, ty + 5), label, self.small, MUTED, width=tw - 12)
            c.text((x + 6, ty + 24), str(value), self.bold, color if value else TEXT)
        top = ty + 52 + 8
        devices = screen.devices = r.device_list(screen.show_all, screen.SORTS[screen.sort])
        screen.listed = bool(devices)
        if not devices:
            msg = ui_message("No devices heard yet") if screen.show_all else ui_message("Nothing flagged nearby")
            self.paragraph(c, msg, top + 8, face=self.bold)
            return
        band = self.row
        entries = [(device_title(d), fmt_rssi(d.get("rssi")), MUTED) for d in devices]
        self.rows(c, entries, screen.index, start=top, bottom=self.bottom - band)
        d = devices[min(screen.index, len(devices) - 1)]
        y = self.bottom - band + (band - self.small.size) // 2
        c.text((self.edge, y), "Wi-Fi" if d["transport"] == "wifi" else ui_message("Bluetooth"), self.small, MUTED)
        c.text_right(self.size - self.edge, y, fmt_rssi(d.get("rssi")), self.small, MUTED)

    def drivealerts(self, c, app, screen):
        """The running wardrive's alerts, newest first; tap one for its detail. Read-only list,
        faithful to drive-alerts.png. touch() sets `chosen` (keep() re-syncs index by identity)."""
        import time as _time
        from quartermaster.ui.recon_screens import category_short, flood_title, fmt_rssi, rssi_color
        alerts = screen.alerts(app)
        if not alerts:
            self.empty_state(c, ui_message("No alerts yet"),
                             ui_message("Alerts of this wardrive are listed here, newest first."))
            return
        screen.keep(alerts)
        band = self.row
        entries = [((flood_title(shown) or shown.get("address") or "\u2014"),
                    _time.strftime("%H:%M", _time.localtime(shown["time"])),
                    AMBER if shown.get("flood") else MUTED) for shown in alerts]
        self.rows(c, entries, screen.index, bottom=self.bottom - band)
        shown = alerts[min(screen.index, len(alerts) - 1)]
        y = self.bottom - band + (band - self.small.size) // 2
        c.text((self.edge, y), category_short(shown["category"]), self.small, MUTED)
        if not shown.get("flood"):
            c.text_right(self.size - self.edge, y, "%s dBm" % fmt_rssi(shown.get("rssi")), self.small,
                         rssi_color(shown.get("rssi")))

    def uploads(self, c, app, screen):
        """Each upload site: its key state, what it has taken and what it said last. Read-only —
        OK uploads all saved, T tests keys, K opens Keys (footer verbs). Faithful to upload-sites.png."""
        from quartermaster.online import uploads as uploads_mod
        from quartermaster.ui.screens.uploads import test_line
        status = app.upload_status()
        text, color = screen.headline(status, app.uploader.clock())
        y = self.paragraph(c, text, self.top, color=color, face=self.small,
                           end=self.top + 2 * (self.small.size + 4)) + 4
        services = uploads_mod.SERVICES
        ch = max(self.small.size * 3, (self.bottom - y) // max(1, len(services)))
        for service in services:
            info = status["services"][service]
            refused = info["blocked"] or info["last_state"] == uploads_mod.AUTH
            c.rect((self.edge, y, self.size - self.edge, y + ch - 8), fill=SURFACE, radius=8)
            c.text((self.edge + 10, y + 8), info["name"], self.body, TEXT)
            label, tint = ((ui_message("NO KEY"), MUTED) if not info["configured"]
                           else (ui_message("KEY REFUSED"), RED) if refused
                           else (ui_message("KEY SAVED"), GOLD))
            c.text_right(self.size - self.edge - 10, y + 10, label, self.small, tint)
            counts = "%d %s · %d %s · %d %s" % (info["sent"], ui_message("Sent").lower(), info["waiting"],
                                                ui_message("waiting"), info["refused"], ui_message("refused"))
            c.text((self.edge + 10, y + 8 + self.body.size + 4), counts, self.small, MUTED)
            line = test_line(app, service)
            if line is None:
                line = (info["last"], MUTED) if info["last"] else (ui_message("Ready"), FAINT)
            c.text_right(self.size - self.edge - 10, y + 8 + self.body.size + 4,
                         c.fit(line[0], self.size - 120, self.small), self.small, line[1])
            y += ch

    def hardware(self, c, app, screen):
        """Every radio / GPS / node as a tappable card: tag + title + short status; the tapped
        card's full detail fills the band. D1: tap a radio card to choose its assignment, a cap
        card to switch it; other cards just select (band shows detail). Faithful to hardware.png."""
        cards = screen.cards(app)
        if not cards:                       # cards() always appends GPS + Bluetooth, so this is defensive
            return
        screen.top = max(0, min(screen.top, len(cards) - 1))
        band = 2 * (self.small.size + 4) + 6
        entries = [("%s  %s" % (card.get("tag", ""), card["title"]),
                    card.get("right") or "", card.get("color", MUTED)) for card in cards]
        self.rows(c, entries, screen.top, bottom=self.bottom - band)
        sel = cards[screen.top]
        if sel.get("detail"):
            self.paragraph(c, sel["detail"], self.bottom - band + 4,
                           color=sel.get("detail_color", MUTED), face=self.small)

    def phonesetup(self, c, app, screen):
        """The setup page's QR + URL + PIN, or why it can't show one. Read-only; Esc closes the
        page. Faithful to phone-setup.png, reusing PhoneSetup's own copy (no new catalog strings)."""
        import time as _time
        from quartermaster.online import qr
        if _time.monotonic() - screen.checked > 3:
            screen.check(app)
        if screen.error:
            self.empty_state(c, ui_message("Setup page unavailable"), screen.error)
            return
        if screen.server is None or not screen.addresses:
            self.empty_state(c, ui_message("Not on a network"),
                             ui_message("Join Wi-Fi first in Settings > Home Wi-Fi. This screen updates by itself. You "
                                        "can also type keys on the Cardputer."))
            return
        url = "http://%s:%d" % (screen.addresses[0], screen.server.port)
        link = "%s/#%s" % (url, screen.server.pin)
        if screen.code[0] != link:
            try:
                screen.code = (link, qr.image(link, scale=6, border=2))
            except ValueError:
                screen.code = (link, None)
        picture = screen.code[1]
        x = self.edge
        if picture is not None:
            c.paste(picture, (self.edge, self.top + 6))
            x = self.edge + picture.width + 18
        y = self.top + 8
        c.text((x, y), ui_message("Scan with your phone"), self.bold, GOLD)
        y += self.bold.size + 8
        c.text((x, y), ui_message("or open this in a browser:"), self.small, MUTED)
        y += self.small.size + 4
        c.text((x, y), url, self.body, TEXT, width=self.size - x - self.edge)
        y += self.body.size + 12
        c.text((x, y), "PIN", self.small, MUTED)
        c.text((x, y + self.small.size + 4), "%s %s" % (screen.server.pin[:3], screen.server.pin[3:]),
               font("display", 40), GOLD)
        y += self.small.size + 4 + 52
        if screen.server.locked:
            status, color = ui_message("Too many wrong PINs. Reopen this screen."), RED
        elif screen.server.saves:
            status, color = ui_message("Saved from the page \u2713"), GREEN
        elif screen.server.visits:
            status, color = ui_message("Page opened"), GREEN
        else:
            status, color = ui_message("Waiting for your phone\u2026"), MUTED
        self.paragraph(c, status, y, color=color, face=self.small)

    def updates(self, c, app, screen):
        """The installed version and what an update check found. Read-only; OK checks or
        installs, R rechecks (footer verbs). Faithful to updates.png; reuses Updates' copy."""
        from quartermaster import __version__
        state, text = app.update_state()[0], screen.words(app)
        c.text((self.edge, self.top + 4), "Quartermaster %s" % __version__, self.bold, GOLD)
        if state in ("busy", "") and app._update_notice is None:
            text, color = "Checking\u2026", MUTED
        else:
            color = screen.COLORS.get(state, AMBER)
        y = self.top + 4 + self.bold.size + 10
        self.paragraph(c, text, y, color=color, face=self.body, end=y + 4 * (self.body.size + 4))
        note = ("Install asks first, then closes and reopens the app. Settings and logs stay."
                if app.update_offer else "Updates install only after confirmation.")
        self.paragraph(c, note, self.bottom - 2 * (self.small.size + 4), color=FAINT, face=self.small)

    def about(self, c, app, screen):
        """Name, version and credits, with the GPL / sponsor card. Read-only; T opens Tips.
        Faithful to about.png; reuses About's copy and assets."""
        from quartermaster import __version__
        from quartermaster.ui.screens.about import REPO, THANKS
        from quartermaster.ui.gfx import image
        c.paste(c.art("quartermaster-logo-dark.png", (200, 140)), (self.edge, self.top + 6))
        x = self.edge + 216
        c.text((x, self.top + 6), "Quartermaster", font("display", 30), GOLD)
        c.text((x, self.top + 48), "Version %s" % __version__, self.body, TEXT)
        c.text((x, self.top + 48 + self.body.size + 6),
               "for the Raspberry Pi" if app.square else "for the CardputerZero", self.small, MUTED)
        c.text((x, self.top + 48 + 2 * (self.body.size + 6)), REPO, self.small, FAINT)
        self.paragraph(c, THANKS, self.top + 48 + 3 * (self.body.size + 6), color=MUTED, face=self.small,
                       end=self.bottom - 64)
        y = self.bottom - 58
        c.rect((self.edge, y, self.size - self.edge, y + 52), fill=WHITE, radius=8)
        c.paste(image("bwm-logo.png", (44, 44)), (self.edge + 12, y + 4))
        c.paste(image("vts-logo.png", (44, 44)), (self.size - self.edge - 56, y + 4))
        c.text_center(self.size // 2, y + 8, "Valleytech Solutions", self.bold, (0, 0, 0))
        c.text_center(self.size // 2, y + 30, "GPL-3.0 open source", self.small, (90, 90, 90))

    def systemclock(self, c, app, screen):
        """Device vs GPS time and NTP/sync state, with one line of guidance. Read-only; OK
        enables NTP, R rechecks (footer verbs). Faithful to system-clock.png; reuses its copy."""
        import time as _time
        from quartermaster.system.clock_health import fresh_gps_epoch, gps_discrepancy
        from quartermaster.ui.screens.system_clock import guidance, health, offset_words, recording, utc
        state = app.clock_health.status()
        fix, now = app.gps.snapshot(), _time.time()
        gps, difference = fresh_gps_epoch(fix), gps_discrepancy(fix, now)
        title, color = health(state, difference)
        c.text((self.edge, self.top + 2), title, self.bold, color)
        if difference is not None:
            c.text_right(self.size - self.edge, self.top + 6, offset_words(difference), self.small, AMBER)
        rows = (("Device UTC", utc(now)), ("GPS UTC", utc(gps)),
                ("Network time (NTP)", {True: ui_message("On"), False: ui_message("Off")}.get(state.ntp, "Unknown")),
                ("Synchronized", {True: ui_message("Yes"), False: ui_message("No")}.get(state.synced, "Unknown")))
        y = self.top + 2 + self.bold.size + 14
        for label, value in rows:
            c.text((self.edge, y), label, self.small, MUTED)
            c.text_right(self.size - self.edge, y, value, self.body, TEXT)
            y += self.body.size + 10
        self.paragraph(c, guidance(state, difference, recording(app)), y + 8, color=TEXT, face=self.small)

    def _notice(self, app, banners):
        """The notice the square UI shows and the landscape UI used to drop: a recon/drive alert
        banner, or an active toast, as (message, color, at_top). ('', _, False) when nothing is
        showing. Mirrors SquareUI.notice_text (banners are tokens — 'drive'/'recon' — not text)."""
        import time as _time
        from quartermaster.alerts import recon as recon_alerts
        from quartermaster.ui import recon_screens
        from quartermaster.ui.recon_text import category_label
        message, color = "", AMBER
        at_top = app.cfg.get("alert_place") == "top" if hasattr(app, "cfg") else False
        if "drive" in banners:
            view = recon_screens.drive_alert(app)
            if view:
                alert = view["alert"]
                message = category_label(alert.get("category"), alert.get("label") or ui_message("Drive alert"))
                color = RED if alert.get("urgent") else AMBER
        elif "recon" in banners:
            alert = recon_screens.fresh_alert(app)
            if alert:
                message = category_label(alert.get("category"), alert["label"])
                color = RED if alert.get("follow") or alert.get("confidence", 0) >= recon_alerts.STRONG else AMBER
        toast = getattr(app, "toast_text", "")
        if toast and _time.monotonic() < getattr(app, "toast_until", 0.0):
            message, color, at_top = toast, getattr(app, "toast_color", AMBER), False
        return message, color, at_top

    def _notice_box(self, c, message, color, y):
        """Draw a bordered notice box at y, record its rect in last_banner_box, return its height."""
        lines = c.wrap(message.replace("\n", "  "), self.size - 2 * self.edge - 12, self.small)[:3]
        h = len(lines) * (self.small.size + 6) + 8
        box = (self.edge, y, self.size - self.edge, y + h)
        c.rect(box, fill=SURFACE, outline=color, radius=6)
        ty = y + 4
        for line in lines:
            c.text((self.edge + 6, ty), line, self.small, color)
            ty += self.small.size + 6
        self.last_banner_box = box
        return h

    def wardrive(self, c, app, screen, banners=()):
        """Native 640x480 live wardrive, faithful to SquareUI's handheld body (square.py:533-611):
        the elapsed clock + GPS-fix state, the Wi-Fi / Bluetooth / Rows counter cards, then the
        recent-device tail; plus the waiting-for-fix and warning/extras branches. D2: an alert or
        toast banner reserves its strip first (so the counters never move under it, mirroring
        hat_wardrive's reserve logic), and Stop is the footer 'OK' button the chrome already draws
        (FOOTER_KEYS maps it to ENTER -> Wardrive.handle -> ask_stop_wardrive)."""
        drive = app.drive
        if drive is None:
            return
        s = drive.status()
        screen.notices(app, s)
        y, bottom = self.top + 4, self.bottom
        message, color, at_top = self._notice(app, banners)
        if message:
            if at_top:
                y += self._notice_box(c, message, color, y) + 4
            else:
                # Draw the box last (its height is known now); reserve the space first.
                lines = min(3, len(c.wrap(message.replace("\n", "  "), self.size - 2 * self.edge - 12, self.small)))
                bottom -= lines * (self.small.size + 6) + 8 + 4
                self._notice_box(c, message, color, bottom + 4)
        if s["waiting_for_fix"]:
            y = self.paragraph(c, ui_message("Waiting for GPS fix"), y, AMBER, end=bottom, face=self.bold)
            self.paragraph(c, join_messages(" ", screens.gps_wait(app, s)), y + 4, MUTED, end=bottom, face=self.small)
            return
        lora_only = getattr(screen, "lora_only", False) or s.get("lora_only")
        if lora_only:
            counts = [(ui_message("Mesh nodes"), s.get("mesh") or 0, GREEN),
                      (ui_message("Packets heard"), (s.get("lora") or {}).get("packets", 0), CYAN)]
        else:
            counts = [("Wi-Fi", s["wifi"], GOLD), (ui_message("Bluetooth"), s["ble"], CYAN),
                      (ui_message("Rows"), s["rows"], GREEN)]
        extras = []
        if s.get("aircraft") is not None:
            extras.append(ui_message("Aircraft %d") % s["aircraft"])
        nodes = sum(1 for adapter in s["adapters"] if adapter.get("method") == "node")
        if nodes:
            extras.append(screens.plural(nodes, "node"))
        warning = screen.warning(app, s)
        c.text((self.edge, y), clock(s["elapsed"]), self.bold, GOLD)
        fix = s["gps"].get("valid")
        c.text_right(self.size - self.edge, y, ui_message("GPS fix") if fix else ui_message("No fix"),
                     self.body, GREEN if fix else AMBER)
        y += self.bold.size + 10
        card_h = 46
        for label, value, tint in counts:
            c.rect((self.edge, y, self.size - self.edge, y + card_h), fill=SURFACE, radius=6)
            c.rect((self.edge, y + 4, self.edge + 3, y + card_h - 4), fill=tint)
            mid = y + card_h // 2
            c.put((self.edge + 14, mid), label, self.body, TEXT, "lm")
            c.put((self.size - self.edge - 12, mid), format(value, ","), font("bold", 30), tint, "rm")
            y += card_h + 4
        if warning and y + self.small.size < bottom:
            y = self.paragraph(c, warning[0], y, warning[1], end=bottom, face=self.small) + 4
        elif extras and y + self.small.size < bottom:
            y = self.paragraph(c, join_messages(" · ", extras), y, GOLD, end=bottom, face=self.small) + 4
        step = self.small.size + 6
        limit = max(0, (bottom - y) // step)
        for device in (drive.tracker.recent(limit, screen.KINDS[screen.filter]) if limit else ()):
            if y + step > bottom:
                break
            wifi = device.kind == "WIFI"
            title = network_title(device.name, getattr(device, "previous_name", ""), device.mac) if wifi \
                else (device.name or device.mac)
            c.text((self.edge, y), title, self.small, MUTED if wifi and not device.name else TEXT,
                   width=self.size - 2 * self.edge)
            y += step

    def notice_strip(self, c, app, banners):
        """Restore the recon/drive alert banner and the active toast the landscape UI dropped
        (D2), as a top overlay. The wardrive screen draws its own (reserving space), so this is
        skipped there by render()."""
        message, color, at_top = self._notice(app, banners)
        if message:
            self._notice_box(c, message, color, self.top + 2)

    def fox_meter(self, c, title, rssi, trend, tint, peak, estimate, history, now):
        """The shared signal meter (the Group-C meter template, faithful to square.py:finder):
        device title, the big RSSI reading + dBm, a trend word, peak + a rough distance, a level
        bar, and the last 30 s of signal as a trace when there is room. Takes already-computed
        values because FoxHunt (app.fox) and the recon Finder (app.recon) derive them from
        different models; each screen's method does that mapping and calls this to draw."""
        from quartermaster.ui.gfx import human_distance, rssi_color
        from quartermaster.ui.screens.base import fmt_rssi
        y = self.top + 4
        c.text((self.edge, y), title, self.bold, TEXT, width=self.size - 2 * self.edge)
        y += self.bold.size + 8
        big = font("display", 48)
        color = rssi_color(rssi) if rssi is not None else FAINT
        reading = fmt_rssi(rssi)
        c.text((self.edge + 2, y), reading, big, color)
        c.text((self.edge + 14 + int(c.text_width(reading, big)), y + big.size - 20), "dBm", self.body, MUTED)
        c.text_right(self.size - self.edge, y + 2, trend, font("display", 28), tint)
        c.text_right(self.size - self.edge, y + 36, ui_message("peak %s dBm") % fmt_rssi(peak), self.small, MUTED)
        if estimate is not None:
            c.text_right(self.size - self.edge, y + 58, ui_message("≈ %s (rough)") % human_distance(estimate),
                         self.small, FAINT)
        y += big.size + 14
        level = 0 if rssi is None else max(0.0, min(1.0, (rssi + 110) / 70))
        c.progress((self.edge, y, self.size - self.edge, y + 16), level, fg=color if rssi is not None else LINE)
        y += 24
        if self.bottom - y >= 30:
            c.rect((self.edge, y, self.size - self.edge, self.bottom - 4), fill=SURFACE, radius=4)
            c.text((self.edge + 8, y + 4), ui_message("LAST 30 s"), self.small, FAINT)
            box = (self.edge, y + self.small.size + 8, self.size - self.edge, self.bottom - 4)
            self._meter_trace(c, box, history, now, tint)

    @staticmethod
    def _meter_trace(c, box, history, now, color):
        """The last 30 s of signal as a line across the box, newest at the right (square.finder.trace)."""
        x0, y0, x1, y1 = box
        points = [(t, v) for t, v in history if v is not None and now - t <= 30.0]
        for (t0, v0), (t1, v1) in zip(points, points[1:]):
            xa = x0 + 2 + (x1 - x0 - 4) * (1 - (now - t0) / 30.0)
            xb = x0 + 2 + (x1 - x0 - 4) * (1 - (now - t1) / 30.0)
            ya = y1 - 2 - (y1 - y0 - 4) * max(0.0, min(1.0, (v0 + 110) / 70))
            yb = y1 - 2 - (y1 - y0 - 4) * max(0.0, min(1.0, (v1 + 110) / 70))
            c.line((xa, ya, xb, yb), fill=color, width=2)

    # FoxHunt layout — the same composite as the Cardputer FoxHunt (fox_screen.py), but RE-LAID to
    # fill the 640x480 panel (Aaron 2027-01-01: "resize to fit, it looks odd without it"). A strict
    # 2x left a ~130px blank band under the trace; FoxHunt's art is ~2.4:1 so it can't scale up
    # uniformly into 4:3 without side-overflow, so instead the sections are spread across the full
    # 40->440 content band with a bigger gauge/fonts. (A maintainer-stated look change, spec §2.3 —
    # the one bespoke screen that needed it; the Finder/FoxMap/AircraftRoute/Wardrive bodies already
    # run top->footer.)
    _FOX_PANEL = (8, 84, 632, 300)      # the heat panel, grown to h216
    _FOX_GAUGE = (500, 208, 116)        # center + radius, kept ROUND (no stretch)
    _FOX_SCALE_Y, _FOX_SCALE_H = 314, 38
    _FOX_TRACE = (8, 362, 632, 432)     # the 30 s trace, grown to h70
    _FOX_BOTTOM = 434                   # content reaches just under the footer line (440)
    _FOX_HDR_Y = 48

    def fox_hunt(self, c, app, screen):
        """The fox hunt composite (spec §2, NOT a signal meter), re-laid to fill the 640x480 panel:
        the device-title header, the heat panel (animated weather behind the big level word, the
        RSSI + trend, and — in HOLY MOLY! — the close-range bar), the semicircle gauge, the
        7-segment heat scale, and the last-30 s trace, spread across the full content band. A hunt
        that has ended (app.fox is None) shows the 'Device lost' empty state. Display-only; the
        V/R/M/D verbs are tappable footer buttons through the chrome, so the body needs no hit-test."""
        from quartermaster.modes import foxhunt
        from quartermaster.ui.gfx import ALARM_FILL, HEAT
        hunt = app.fox
        if hunt is None:
            self.empty_state(c, ui_message("Device lost"), ui_message("It has not been heard for a while."))
            return
        r = hunt.snapshot()
        phase = r.get("now", 0.0)
        state, level = r.get("state"), r.get("level")
        hot = level if state in (foxhunt.LIVE, foxhunt.COASTING) and level is not None else None
        fix = app.gps.snapshot() if getattr(app, "gps", None) else {}
        here = (fix["latitude"], fix["longitude"]) if fix.get("valid") else None
        flashing = hot == foxhunt.HOLY and state == foxhunt.LIVE
        if flashing and int(phase * 4) % 2 == 0:
            c.rect((0, self.top - 2, self.size, self._FOX_BOTTOM), fill=ALARM_FILL)
        self._fox_header(c, screen.target)
        self._fox_panel(c, r, hot, phase, here, screen.target)
        self._fox_gauge(c, r, hot)
        self._fox_scale(c, r, hot)
        self._fox_trace(c, r, hunt)
        if flashing:
            edge = HEAT[6] if int(phase * 4) % 2 == 0 else HEAT[5]
            c.rect((0, self.top - 2, self.size - 1, self._FOX_BOTTOM), outline=edge, width=2)

    def _fox_header(self, c, target):
        """The device-title row (category pill, W/B, name, channel·band)."""
        from quartermaster.ui.recon_screens import category_pill, device_title
        from quartermaster.radio.wifi import band_of
        x, y = 12, self._FOX_HDR_Y
        if target.get("category"):
            x += category_pill(c, x, y + 3, target["category"]) + 8
        wifi = target.get("transport") == "wifi"
        c.text((x, y + 2), "W" if wifi else "B", font("monob", 20), GOLD if wifi else CYAN)
        x += 22
        if wifi and target.get("channel"):
            band = band_of(target.get("frequency"))
            where = ui_message("ch %s%s") % (target["channel"], "  ·  %s GHz" % band if band else "")
        elif wifi:
            where = "Wi-Fi"
        else:
            where = ui_message("Bluetooth")
        right = font("mono", 18)
        c.text_right(self.size - 12, y + 5, where, right, MUTED)
        room = self.size - 26 - x - int(c.text_width(where, right))
        c.text((x, y), device_title({"transport": target.get("transport"), "name": target.get("name"),
                                     "vendor": target.get("vendor"), "category": target.get("category"),
                                     "label": target.get("label"), "address": target.get("address")}),
               font("bold", 22), TEXT, width=max(40, room))

    def _fox_panel(self, c, r, hot, phase, here, target):
        """The heat panel: weather behind the big level word, RSSI + trend, close-range bar in HOLY
        MOLY!, then the subtitle/peak lines — 2x of FoxHunt.panel."""
        from quartermaster.modes import foxhunt
        from quartermaster.ui.screens.base import fmt_rssi
        x0, y0, x1, y1 = self._FOX_PANEL
        state = r.get("state")
        c.rect(self._FOX_PANEL, fill=SURFACE, radius=12)
        if hot is not None:
            self._fox_weather(c, hot, phase, state == foxhunt.LIVE)
        word, color, lines = self._fox_words(r, hot, here, target)
        size = 56 if c.text_width(word, font("display", 56)) <= 420 else 46
        shake = (2 if int(phase * 12) % 2 else -2) if hot == foxhunt.HOLY and state == foxhunt.LIVE else 0
        c.text((x0 + 18 + shake, y0 + 10), word, font("display", size), color)
        y = y0 + 104
        rssi = r.get("smoothed") if hot is not None else None
        if rssi is not None:
            big = font("monob", 36)
            c.text((x0 + 18, y - 6), fmt_rssi(rssi), big, TEXT)
            x = x0 + 28 + c.text_width(fmt_rssi(rssi), big)
            c.text((x, y + 12), "dBm", font("bold", 22), MUTED)
            self._fox_trend(c, x + 60, y, r.get("trend", 0))
        else:
            y -= 30
        room = 2 if rssi is not None else 3
        if hot == foxhunt.HOLY and state == foxhunt.LIVE:
            self._fox_close_range(c, x0 + 18, y + 56, r.get("within", 0.0))
            lines, room, y = lines[1:], room - 1, y + 34
        for i, (line, tint) in enumerate(lines[:room]):
            c.text((x0 + 18, y + 54 + i * 28), line, font("ui", 20), tint, width=420)

    def _fox_words(self, r, hot, here, target):
        """The big word, its colour and the lines under it — 2x-independent, from FoxHunt.words."""
        from quartermaster.modes import foxhunt
        from quartermaster.ui.gfx import HEAT, bearing, compass, distance_m, human_distance
        from quartermaster.ui.fox_screen import LEVEL_NAMES, SUBTITLE, hunt_note
        from quartermaster.ui.screens.base import fmt_rssi
        state = r.get("state")
        notes = [(hunt_note(n), FAINT) for n in r.get("notes", ())]
        if state == foxhunt.STARTING:
            return ui_message("TUNING IN"), MUTED, [(ui_message("Setting up the radios for this device."), MUTED)] + notes
        if state == foxhunt.LISTENING:
            return ui_message("LISTENING"), MUTED, [(ui_message("Waiting to hear it. Hold still a moment."), MUTED)] + notes
        if state == foxhunt.LOST and r.get("searching"):
            found = r.get("lookalikes", 0)
            line = (ui_message("%d lookalikes. Waiting for a clear match.") % found if found > 1 else
                    ui_message("Listening for it under a new address."))
            return ui_message("SEARCHING"), AMBER, [(ui_message("It went quiet. It may have a new address."), AMBER),
                                                    (line, MUTED)] + notes
        if state == foxhunt.LOST:
            lines = [(ui_message("Not heard for %d s. Keep moving.") % r.get("age", 0), AMBER)]
            if target.get("transport") == "ble" and target.get("address_type") in (1, 3):
                lines.append((ui_message("If it changed address, the hunt looks for it."), MUTED))
            return ui_message("SIGNAL LOST"), AMBER, lines + notes
        peak = ui_message("Peak %s dBm") % fmt_rssi(r.get("peak"))
        spot = r.get("hot_spot")
        where = spot[:2] if spot else r.get("peak_fix")
        if where and here:
            meters = distance_m(here, where)
            if meters >= 5:
                peak += ui_message("  ·  hottest %s %s") % (human_distance(meters), compass(bearing(here, where)))
        if state == foxhunt.COASTING:
            return LEVEL_NAMES[hot], HEAT[hot], [(ui_message("Last heard %d s ago") % r.get("age", 0), AMBER), (peak, MUTED)]
        return LEVEL_NAMES[hot], HEAT[hot], [(SUBTITLE[hot], TEXT), (peak, MUTED)]

    def _fox_trend(self, c, x, y, trend):
        """The warmer/colder/steady arrow + word beside the RSSI."""
        from quartermaster.ui.gfx import HEAT
        f = font("bold", 22)
        if trend > 0:
            c.draw.polygon([(x, y + 26), (x + 20, y + 26), (x + 10, y + 6)], fill=HEAT[4])
            c.text((x + 28, y + 6), ui_message("WARMER"), f, HEAT[4])
        elif trend < 0:
            c.draw.polygon([(x, y + 6), (x + 20, y + 6), (x + 10, y + 26)], fill=HEAT[1])
            c.text((x + 28, y + 6), ui_message("COLDER"), f, HEAT[1])
        else:
            c.rect((x, y + 14, x + 20, y + 18), fill=MUTED)
            c.text((x + 28, y + 6), ui_message("STEADY"), f, MUTED)

    def _fox_close_range(self, c, x, y, within):
        """The HOLY MOLY! close-range bar (a few steps away → touching)."""
        from quartermaster.ui.gfx import HEAT, HEAT_DIM
        from quartermaster.ui.fox_screen import CLOSE_WORDS
        width, height = 230, 22
        c.rect((x, y, x + width, y + height), fill=HEAT_DIM[6], radius=8)
        filled = round(width * max(0.0, min(1.0, within)))
        if filled >= 10:
            c.rect((x, y, x + filled, y + height), fill=HEAT[6], radius=8)
        for i in range(1, 6):
            c.line((x + width * i / 6, y + 3, x + width * i / 6, y + height - 3), fill=SURFACE)
        said = next(word for edge, word in CLOSE_WORDS if within < edge)
        c.text((x + width + 16, y - 1), said, font("bold", 22), HEAT[6])

    def _fox_weather(self, c, hot, phase, live):
        """The per-level animation behind the words (snow → sun → haze → flames) — 2x of
        FoxHunt.weather, reusing fox_screen's geometry-pure snowflake/sun/flame helpers."""
        import math
        from quartermaster.modes import foxhunt
        from quartermaster.ui.gfx import HEAT, HEAT_DIM
        from quartermaster.ui.fox_screen import flame, snowflake, sun
        x0, y0, x1, y1 = self._FOX_PANEL
        if hot <= 1:
            flakes = ((300, 0.0, 12), (352, 0.45, 10), (256, 0.7, 8), (384, 0.2, 8), (208, 0.9, 10),
                      (120, 0.3, 8), (48, 0.6, 10)) if hot == 0 else ((328, 0.1, 10), (372, 0.6, 8), (192, 0.35, 8))
            for i, (x, start, size) in enumerate(flakes):
                fall = (start + phase * (0.12 if hot == 0 else 0.07)) % 1.0
                y = y0 + 12 + fall * (y1 - y0 - 24)
                snowflake(c, x + 6 * math.sin(phase + i), y, size, HEAT_DIM[hot])
        elif hot <= 3:
            sun(c, 352, y0 + 30, 10 if hot == 2 else 14, 8 if hot == 2 else 12, HEAT[hot], phase)
        elif hot == 4:
            for i, x in enumerate((412, 444, 592, 620)):
                points = [(x + 6 * math.sin(phase * 5 + v / 6.0 + i), y1 - 8 - v) for v in range(0, 88, 8)]
                c.line(points, fill=HEAT_DIM[4], width=2)
        else:
            flicker = [0.75 + 0.25 * math.sin(phase * 9 + i * 1.7) for i in range(6)]
            for i, x in enumerate((404, 444, 560, 600)):
                flame(c, x, y1 - 2, 46 * flicker[i], 15, HEAT[5] if hot == 5 else HEAT[6], HEAT[4])
            if hot == foxhunt.HOLY:
                cx, cy = x0 + 152, y0 + 30
                for i in range(12):
                    angle = 2 * math.pi * i / 12 + phase
                    c.line((cx + 68 * math.cos(angle), cy + 18 * math.sin(angle),
                            cx + 160 * math.cos(angle), cy + 28 * math.sin(angle)), fill=HEAT_DIM[6], width=2)
            elif live and int(phase * 3) % 2 == 0:
                c.rect(self._FOX_PANEL, outline=HEAT[5], radius=12)

    def _fox_gauge(self, c, r, hot):
        """The semicircle heat gauge with needle and % readout — 2x of FoxHunt.gauge."""
        import math
        from quartermaster.ui.gfx import HEAT, HEAT_DIM, LINE
        from quartermaster.ui.fox_screen import LEVEL_NAMES
        cx, cy, rad = self._FOX_GAUGE
        box = (cx - rad, cy - rad, cx + rad, cy + rad)
        count = len(LEVEL_NAMES)
        span = 180.0 / count
        for i in range(count):
            lit = hot is not None and i <= hot
            c.draw.arc(box, 180 + i * span + 1.5, 180 + (i + 1) * span - 1.5,
                       fill=HEAT[i] if lit else HEAT_DIM[i], width=22)
        for i in range(count + 1):
            angle = math.radians(180 + i * span)
            c.line((cx + (rad + 5) * math.cos(angle), cy + (rad + 5) * math.sin(angle),
                    cx + (rad + 13) * math.cos(angle), cy + (rad + 13) * math.sin(angle)), fill=LINE)
        where = 0.0 if hot is None else (hot + r.get("within", 0.0)) / count
        angle = math.radians(180 + 180 * max(0.0, min(1.0, where)))
        tip = (cx + (rad - 30) * math.cos(angle), cy + (rad - 30) * math.sin(angle))
        color = HEAT[hot] if hot is not None else FAINT
        c.line((cx, cy, tip[0], tip[1]), fill=color, width=7)
        c.draw.ellipse((cx - 12, cy - 12, cx + 12, cy + 12), fill=SURFACE_2, outline=color, width=3)
        if hot is not None:
            c.text_center(cx, cy + 16, "%d%%" % round(100 * where), font("monob", 22), TEXT)

    def _fox_scale(self, c, r, hot):
        """The 7-segment heat scale (VERY COLD … HOLY MOLY!) with the within-level marker — 2x of
        FoxHunt.scale, with boxes sized to the 14px names (fox_screen.scale_boxes is 7px-internal)."""
        from quartermaster.ui.gfx import BG, HEAT, HEAT_DIM
        from quartermaster.ui.fox_screen import LEVEL_NAMES
        f = font("bold", 16)
        x0, x1, gap = 10, self.size - 10, 5
        widths = [c.text_width(n, f) for n in LEVEL_NAMES]
        spare = (x1 - x0 - gap * (len(widths) - 1) - sum(widths)) / len(widths)
        boxes, x = [], x0
        for w in widths:
            boxes.append((round(x), round(x + w + spare)))
            x += w + spare + gap
        sy, sh = self._FOX_SCALE_Y, self._FOX_SCALE_H
        for i, (left, right) in enumerate(boxes):
            lit = hot is not None and i <= hot
            c.rect((left, sy, right, sy + sh), fill=HEAT[i] if lit else HEAT_DIM[i], radius=8)
            if i == hot:
                c.rect((left, sy, right, sy + sh), outline=TEXT, radius=8)
            c.text_center((left + right) / 2, sy + 10, LEVEL_NAMES[i], f, BG if lit else HEAT[i])
        if hot is not None:
            left, right = boxes[hot]
            x = left + (right - left) * r.get("within", 0.0)
            c.draw.polygon([(x - 7, sy - 10), (x + 7, sy - 10), (x, sy - 2)], fill=TEXT)

    def _fox_trace(self, c, r, hunt):
        """The last-30 s signal trace (heat-coloured line over the step gridlines) — 2x of
        FoxHunt.trace, with the lead-radio / scale footer line."""
        from quartermaster.modes import foxhunt
        from quartermaster.ui.gfx import FAINT, HEAT, LINE
        from quartermaster.system.language import count_message
        x0, y0, x1, y1 = self._FOX_TRACE
        c.rect(self._FOX_TRACE, fill=SURFACE, radius=8)
        steps = r.get("steps") or []
        if steps:
            low, high = steps[0] - 12.0, r.get("span", (0.0, steps[-1] + 8.0))[1]
        else:
            low, high = -100.0, -30.0

        def y_of(v):
            return y1 - 4 - (y1 - y0 - 8) * max(0.0, min(1.0, (v - low) / (high - low)))
        for step in steps:
            y = y_of(step)
            if y < y0 + 22:
                continue
            for x in range(x0 + 8, x1 - 4, 12):
                c.line((x, y, x + 4, y), fill=LINE)
        now = r.get("now", 0.0)
        points = [(t, v) for t, v in r.get("history", ()) if now - t <= 30.0]
        for (t0, v0), (t1, v1) in zip(points, points[1:]):
            xa = x0 + 4 + (x1 - x0 - 8) * (1 - (now - t0) / 30.0)
            xb = x0 + 4 + (x1 - x0 - 8) * (1 - (now - t1) / 30.0)
            tint = HEAT[foxhunt.level_for(v1, steps)] if steps else HEAT[3]
            c.line((xa, y_of(v0), xb, y_of(v1)), fill=tint, width=2)
        c.text((x0 + 12, y0 + 6), ui_message("LAST 30 s"), font("bold", 14), FAINT)
        sources = r.get("sources", ())
        lead = next((s for s in sources if s.get("lead")), None)
        if lead is not None:
            said = "%s  %.1f/s" % (lead["name"], lead["rate"])
            others = len(sources) - 1
            if others > 0:
                said += "  +%d" % others
            if r.get("trim"):
                said = ui_message("scale %+d dB  %s") % (round(r["trim"]), said)
        else:
            said = count_message(len(hunt.radios()), "%d radio listening", "%d radios listening")
        c.text_right(x1 - 12, y0 + 6, c.fit(said, 460, font("mono", 16)), font("mono", 16), MUTED)

    def finder(self, c, app, screen):
        """The recon Finder: walk towards a device by its signal. Reuses fox_meter() (C2). When the
        signal is None the meter shows a stale/waiting word instead of a trend (square.py:909)."""
        from quartermaster.ui.recon_screens import device_title
        device = app.recon.device(*screen.key)
        if device is None:
            self.empty_state(c, ui_message("Device lost"), ui_message("It has not been heard for a while."))
            return
        now, rssi, history, (trend, tint), estimate = screen.reading(app, device)
        if rssi is None:
            trend = ui_message("Signal stale") if device.get("rssi") is not None else ui_message("Waiting for signal")
            tint = MUTED
        self.fox_meter(c, device_title(device), rssi, trend, tint, screen.peak, estimate, history, now)

    def fox_map(self, c, app, screen):
        """The fox-hunt trail, north up, each step colored by the heat heard there, with the
        hottest spot and where you are — faithful to fox-hunt-map.png. The map fills a left box,
        a text panel sits beside it. Ports the screen's own heat-coloring math (draw_route is
        single-colour and would lose 'which way is hot')."""
        hunt = app.fox
        if hunt is None:
            self.empty_state(c, ui_message("Device lost"), ui_message("It has not been heard for a while."))
            return
        r = hunt.snapshot()
        fix = app.gps.snapshot()
        here = (fix["latitude"], fix["longitude"]) if fix.get("valid") else None
        trail, spot, steps = r.get("trail", []), r.get("hot_spot"), r.get("steps")
        mx1 = self.size * 3 // 5
        mb = (self.edge, self.top + 4, mx1, self.bottom)
        c.rect(mb, fill=SURFACE, radius=6)
        if here is None and not trail:
            cx, cy = (mb[0] + mb[2]) // 2, (mb[1] + mb[3]) // 2
            c.text_center(cx, cy - 12, ui_message("Waiting for a GPS fix"), self.bold, AMBER)
            c.text_center(cx, cy + 12, ui_message("The trail starts once the GPS has one."), self.small, MUTED)
        else:
            self._fox_plot(c, mb, trail, spot, here, steps)
        self._fox_side(c, mx1 + 14, self.top + 4, r, spot, here)

    @staticmethod
    def _fox_plot(c, box, trail, spot, here, steps):
        import math
        from quartermaster.modes import foxhunt
        from quartermaster.ui.gfx import HEAT, HEAT_DIM, distance_m
        x0, y0, x1, y1 = box
        places = [p[:2] for p in trail] + ([here] if here else []) + ([spot[:2]] if spot else [])
        if not places:
            return
        lat0 = sum(p[0] for p in places) / len(places)
        lon0 = sum(p[1] for p in places) / len(places)
        squash = math.cos(math.radians(lat0))

        def meters(p):
            return (p[1] - lon0) * 111320.0 * squash, (p[0] - lat0) * 110540.0
        pts = [meters(p) for p in places]
        reach = max([20.0] + [max(abs(a), abs(b)) for a, b in pts]) * 1.15
        mid = ((x0 + x1) / 2, (y0 + y1) / 2)
        scale = min(x1 - x0 - 24, y1 - y0 - 24) / 2 / reach

        def xy(p):
            a, b = meters(p)
            return mid[0] + a * scale, mid[1] - b * scale
        for ring in (0.5, 1.0):
            rr = reach * scale * ring
            c.draw.ellipse((mid[0] - rr, mid[1] - rr, mid[0] + rr, mid[1] + rr), outline=LINE)
        level_of = (lambda v: foxhunt.level_for(v, steps)) if steps else (lambda v: 3)
        drawn = [(xy(p[:2]), level_of(p[2])) for p in trail]
        for (a, _), (b, level) in zip(drawn, drawn[1:]):
            c.line((a[0], a[1], b[0], b[1]), fill=HEAT_DIM[level], width=3)
        for (px, py), level in drawn:
            c.draw.ellipse((px - 3, py - 3, px + 3, py + 3), fill=HEAT[level])
        if spot and here and distance_m(here, spot[:2]) >= 5:
            (ax, ay), (bx, by) = xy(here), xy(spot[:2])
            length = math.hypot(bx - ax, by - ay) or 1.0
            i = 0.0
            while i < length:
                s, e = i / length, min(1.0, (i + 5) / length)
                c.line((ax + (bx - ax) * s, ay + (by - ay) * s, ax + (bx - ax) * e, ay + (by - ay) * e), fill=HEAT[6])
                i += 10
        if spot:
            px, py = xy(spot[:2])
            c.draw.ellipse((px - 8, py - 8, px + 8, py + 8), outline=HEAT[6], width=2)
        if here:
            px, py = xy(here)
            c.draw.ellipse((px - 6, py - 6, px + 6, py + 6), outline=CYAN, width=2)
            c.draw.ellipse((px - 2, py - 2, px + 2, py + 2), fill=TEXT)
        nx, ny = x1 - 16, y0 + 8
        c.draw.polygon([(nx, ny), (nx - 5, ny + 11), (nx + 5, ny + 11)], fill=GOLD)

    def _fox_side(self, c, x, y, r, spot, here):
        from quartermaster.modes import foxhunt
        from quartermaster.ui.fox_screen import LEVEL_NAMES
        from quartermaster.ui.gfx import HEAT, bearing, compass, distance_m, human_distance
        from quartermaster.ui.screens.base import fmt_rssi
        state, level = r.get("state"), r.get("level")
        live = state in (foxhunt.LIVE, foxhunt.COASTING) and level is not None
        c.text((x, y), LEVEL_NAMES[level] if live else ui_message("NOT HEARD"), font("display", 22),
               HEAT[level] if live else AMBER, width=self.size - x - self.edge)
        yy = y + 34
        if live and r.get("smoothed") is not None:
            c.text((x, yy), "%s dBm" % fmt_rssi(r["smoothed"]), font("monob", 20), TEXT)
            yy += 30
        yy += 8
        c.text((x, yy), ui_message("HOTTEST SPOT"), self.small, FAINT)
        yy += 24
        if spot and here:
            metres = distance_m(here, spot[:2])
            way = ui_message("Here") if metres < 5 else "%s %s" % (human_distance(metres),
                                                                   compass(bearing(here, spot[:2])))
            c.text((x, yy), way, font("monob", 22), HEAT[6])
            c.text((x, yy + 30), ui_message("%s dBm there") % fmt_rssi(spot[2]), self.small, MUTED)
        elif spot:
            c.text((x, yy), "%s dBm" % fmt_rssi(spot[2]), font("monob", 22), HEAT[6])
            c.text((x, yy + 30), ui_message("Waiting for a GPS fix"), self.small, AMBER)
        else:
            c.text((x, yy), ui_message("Walk to start"), self.small, MUTED)
            c.text((x, yy + 22), ui_message("the trail."), self.small, MUTED)
        trail = r.get("trail", [])
        walked = sum(distance_m(a[:2], b[:2]) for a, b in zip(trail, trail[1:]))
        c.text((x, self.bottom - 24), ui_message("Trail %s") % human_distance(walked), self.small, FAINT)

    def route(self, c, app, screen):
        """An aircraft's ground track fitted into a left map box, with its last-fix info and the
        positions heard laid out beside it (faithful to aircraft-route.png — side by side, not a
        mode switch). Reuses sky_screens.draw_route + route_legend; the native width fits both."""
        from quartermaster.ui import sky_screens
        viewer = screen.viewer
        seen, here = viewer.find(screen.code), viewer.here()
        parts = viewer.parts(screen.code)
        points = [point for part in parts for point in part]
        age = max(0, viewer.mono() - points[-1][0]) if points else None
        stale = age is not None and age > sky_screens.STALE_SECONDS
        mx1 = self.size * 3 // 5
        mono = font("mono", 14)
        layout = sky_screens.draw_route(c, (self.edge, self.top + 2, mx1, self.bottom), parts, here, mono,
                                        seen.track if seen is not None else None, stale)
        x, y = mx1 + 14, self.top + 2
        right = self.size - self.edge
        if not points:
            c.text((x, y + 12), ui_message("No position heard yet."), self.body, MUTED, width=right - x)
            c.text((x, y + 48), ui_message("Track needs decoded aircraft positions."), self.small, FAINT,
                   width=right - x)
            return
        c.text((x, y), ui_message("Last fix %s ago") % ago(age), self.bold, AMBER if stale else CYAN)
        c.text((x, y + 26), "%s · %s" % (feet(points[-1][3]), knots(seen.gs if seen else None)), mono, TEXT,
               width=right - x)
        km, angle = sky_screens.place(seen, here) if seen else (None, None)
        c.text((x, y + 48), (ui_message("From you: ") + far(km, angle)) if here is not None
               else ui_message("No receiver GPS fix"), self.small, MUTED if here is not None else AMBER,
               width=right - x)
        sky_screens.route_legend(c, x, y + 72, self.small)
        c.text((x, y + 94), ui_message("Gaps = no position"), self.small, FAINT)
        c.text((x, y + 112), ui_message("Receiver off map") if here is not None and layout["receiver"] is None
               else ui_message("+ You") if layout["receiver"] is not None else ui_message("Track centered"),
               self.small, GREEN if layout["receiver"] is not None else FAINT)
        rows = screen.recent(here)
        ry = y + 140
        step = self.small.size + 10
        visible = max(1, (self.bottom - ry) // step)
        screen.top = max(0, min(screen.top, max(0, len(rows) - visible)))
        # Record the list geometry so AircraftRoute.touch can drag-scroll it (the "F/X Points" keys
        # have no single-tap touch equivalent).
        self._route_scroll = (step, len(rows), visible)
        c.text((x, y + 132), screens.plural(len(rows), "position") + ui_message(" · newest first"), self.small, FAINT)
        for age_s, alt, km in rows[screen.top:screen.top + visible]:
            if ry + step > self.bottom:
                break
            c.text((x, ry), ago(age_s), mono, MUTED)
            c.text_right(x + 150, ry, "—" if alt is None else "%dft" % alt, mono, TEXT)
            c.text_right(right, ry, far(km), mono, GOLD if km is not None else FAINT)
            ry += step

    # --- render dispatch ---------------------------------------------------

    def canvas(self):
        return Canvas((self.size, self.height))

    def notice(self, text):
        """A full-panel notice image (the busy() parallel)."""
        c = self.canvas()
        self.paragraph(c, text, self.top + 8, color=GOLD, face=self.bold)
        return c.image

    # --- Confirm modal (centered dialog card; tap a choice to fire it) -----

    def confirm(self, c, app, screen):
        """A question shown as a centered dialog card; one big button per choice, tap to fire.

        A modal reads as a card floating over the UI, not a screen takeover: the card is inset
        from every edge and holds the title, wrapped detail, and a button row. The narrow
        Cardputer collapses a 3-way Confirm into a single cycling cap (square.py); at 640 wide
        every choice is its own target, so touch never has to cycle. Each button's rect is
        recorded for ``confirm_at()`` — the one source for both the draw and the hit-test.
        """
        labels = screen.labels
        card_w = min(540, self.size - 4 * self.edge)
        card_h = 260
        cx0 = (self.size - card_w) // 2
        cy0 = self.top + (self.bottom - self.top - card_h) // 2
        cx1, cy1 = cx0 + card_w, cy0 + card_h
        self._confirm_card = (cx0, cy0, cx1, cy1)
        c.rect((cx0, cy0, cx1, cy1), fill=SURFACE, outline=LINE, radius=14)
        c.text((cx0 + 16, cy0 + 14), screen.title, self.bold, TEXT, width=card_w - 32)
        y = cy0 + 20 + self.bold.size
        for line in c.wrap(screen.words, card_w - 32, self.small)[:4]:
            c.text((cx0 + 16, y), line, self.small, MUTED)
            y += self.small.size + 8
        gap, by1 = 10, cy1 - 16
        by0 = by1 - 52
        width = (card_w - 32 - gap * (len(labels) - 1)) // len(labels)
        buttons = []
        for i, label in enumerate(labels):
            x = cx0 + 16 + i * (width + gap)
            selected = i == screen.choice
            risky = i == 2 or (screen.danger and i == 1)
            fill = (RED if risky else GOLD) if selected else SURFACE_2
            ink = (WHITE if risky else GOLD_INK) if selected else TEXT
            face = self.bold if c.text_width(label, self.bold) <= width - 16 else self.small
            c.rect((x, by0, x + width, by1), fill=fill, outline=LINE, radius=10)
            c.text((x + width / 2, (by0 + by1) / 2), label, face, ink, width=width - 12, anchor="mm")
            buttons.append((i, (x, by0, x + width, by1)))
        self._confirm_buttons = buttons

    def confirm_at(self, x, y):
        """The choice index of the Confirm button under a point, or ``None``."""
        for i, (x0, y0, x1, y1) in self._confirm_buttons:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return i
        return None

    def picker(self, c, app, screen):
        """A full-screen option list; a tap on a row chooses it.

        Drawn through ``rows()`` (label left, detail right), so the generic row-tap path
        (set ``index``, send ENTER) and drag-scroll drive it with no Picker-specific touch
        code; ``Picker.handle(ENTER)`` then pops and fires ``on_select``. The screen title
        already shows in the status bar, so the body is just the list — same as every other
        list screen.
        """
        self.rows(c, [(label, detail, MUTED) for _, label, detail in screen.options], selected=screen.index)

    def interim(self, c, app, screen):
        """Not-yet-native screens: an explicit 2x scale of their own 320x170 render, marked."""
        source = Canvas()
        try:
            screen.render(source, app)
        except Exception:
            pass
        scaled = source.image.resize((self.size, self.size * PANEL_LOGICAL_H // PANEL_LOGICAL_W),
                                     Image.Resampling.NEAREST)
        c.paste(scaled, (0, self.top))
        c.text((self.edge, self.height - self.small.size - 4), "native layout pending (Phase 2b)", self.small, MUTED)

    def render(self, app, banners=()):
        """Mirror SquareUI.render: heading, per-family dispatch, footer; return the image."""
        screen = app.screen
        self.sync(screen)
        self._forget_rows()         # this frame's rows() calls re-record what is drawn
        self.last_banner_box = None  # re-recorded below if a banner/toast is shown this frame
        self._route_scroll = None    # AircraftRoute list geometry (step, count, visible) for drag-scroll
        c = self.canvas()
        self.heading(c, app, screen)
        if isinstance(screen, screens.Home):
            self.home(c, app, screen)
            self.last_path = "home"
        elif isinstance(screen, screens.Details):
            self.details(c, app, screen)
            self.last_path = "details"
        elif isinstance(screen, screens.Settings):
            self.settings(c, app, screen)
            self.last_path = "settings"
        elif isinstance(screen, screens.Confirm):
            self.confirm(c, app, screen)
            self.last_path = "confirm"
        elif isinstance(screen, screens.Picker):
            self.picker(c, app, screen)
            self.last_path = "picker"
        elif isinstance(screen, screens.Logs):
            self.logs(c, app, screen)
            self.last_path = "logs"
        elif isinstance(screen, screens.Keys):
            self.keys(c, app, screen)
            self.last_path = "keys"
        elif isinstance(screen, Captures):
            self.captures(c, app, screen)
            self.last_path = "captures"
        elif isinstance(screen, AircraftList):
            self.aircraft(c, app, screen)
            self.last_path = "aircraft"
        elif isinstance(screen, screens.Summary):
            self.summary(c, app, screen)
            self.last_path = "summary"
        elif isinstance(screen, Recon):
            self.recon(c, app, screen)
            self.last_path = "recon"
        elif isinstance(screen, DriveAlerts):
            self.drivealerts(c, app, screen)
            self.last_path = "drivealerts"
        elif isinstance(screen, screens.Uploads):
            self.uploads(c, app, screen)
            self.last_path = "uploads"
        elif isinstance(screen, screens.Hardware):
            self.hardware(c, app, screen)
            self.last_path = "hardware"
        elif isinstance(screen, screens.PhoneSetup):
            self.phonesetup(c, app, screen)
            self.last_path = "phonesetup"
        elif isinstance(screen, screens.Updates):
            self.updates(c, app, screen)
            self.last_path = "updates"
        elif isinstance(screen, screens.About):
            self.about(c, app, screen)
            self.last_path = "about"
        elif isinstance(screen, SystemClock):
            self.systemclock(c, app, screen)
            self.last_path = "systemclock"
        elif isinstance(screen, screens.Wardrive):
            self.wardrive(c, app, screen, banners)
            self.last_path = "wardrive"
        elif isinstance(screen, FoxHunt):
            self.fox_hunt(c, app, screen)
            self.last_path = "fox_hunt"
        elif isinstance(screen, ReconFinder):
            self.finder(c, app, screen)
            self.last_path = "finder"
        elif isinstance(screen, FoxMap):
            self.fox_map(c, app, screen)
            self.last_path = "fox_map"
        elif isinstance(screen, AircraftRoute):
            self.route(c, app, screen)
            self.last_path = "route"
        elif hasattr(screen, "square"):
            screen.square(self, c, app)     # reuse the screen's widget-pure body, unmodified
            self.last_path = "square"
        else:
            self.interim(c, app, screen)
            self.last_path = "interim"
        if self.last_path != "wardrive":        # the wardrive body draws its own reserved banner
            self.notice_strip(c, app, banners)
        self.footer(c, app, screen)
        return c.image

    # --- touch dispatch ----------------------------------------------------

    def touch(self, gesture, app):
        """Route a recognised gesture to an action; additive to the keyboard path.

        The screen gets first refusal (bespoke screens consume their own gestures); then,
        for a generic list screen: a vertical drag scrolls; a tap on BACK pops, on a footer
        button fires that verb, on a row selects it and opens it. A tap on nothing does
        nothing.
        """
        screen = app.screen
        if screen.touch(gesture, app):
            return
        if gesture.kind == "drag":
            self.scroll_by(gesture.dy, self._row_total)
            return
        if gesture.kind == "long":
            # Arm the row the finger is on, and remember the entry drawn there so the armed row
            # follows that entry (not a raw index) if the list changes before the commit. Only
            # arm on a screen that can actually delete — a delete reveal that can never fire is
            # a misleading affordance.
            i, self._armed_dx = self.row_at(gesture.x, gesture.y), 0
            if (i is not None and hasattr(screen, "delete_row")
                    and 0 <= i - self._drawn_from < len(self._drawn)):
                self._armed_row, self._armed_entry = i, self._drawn[i - self._drawn_from]
            else:
                self._armed_row, self._armed_entry = None, None
            return
        if gesture.kind == "armed":
            self._armed_dx = gesture.dx
            return
        if gesture.kind == "armed_commit":
            self._armed_dx = 0
            if self._armed_entry is None or not hasattr(screen, "delete_row"):
                self._armed_row = self._armed_entry = None
                return
            self.render(app)                    # re-read the live list; rows() re-binds _armed_row
            i = self._armed_row                 # the grabbed entry's current index, or None if gone
            self._armed_row = self._armed_entry = None
            if i is not None:
                screen.delete_row(i, app)
            return
        if gesture.kind == "armed_cancel":
            self._armed_row, self._armed_entry, self._armed_dx = None, None, 0
            return
        if gesture.kind == "tap":
            if self.back_at(gesture.x, gesture.y):
                screen.handle(Key("ESC"), app)
                return
            verb = self.footer_at(gesture.x, gesture.y)
            if verb:
                # Hints carry display labels ("OK", "Esc", "Space"); dispatch the canonical key
                # name so the button is not inert (Key("OK") != "ENTER").
                screen.handle(Key(self.FOOTER_KEYS.get(verb, verb)), app)
                return
            if isinstance(screen, screens.Confirm):
                # A tap on a choice fires it directly (set choice, send ENTER) — the same
                # pop+fire path the keyboard takes, minus the L/R cycling. A tap on empty
                # dialog space does nothing; BACK/footer above still cancel.
                j = self.confirm_at(gesture.x, gesture.y)
                if j is not None:
                    screen.choice = j
                    screen.handle(Key("ENTER"), app)
                return
            i = self.row_at(gesture.x, gesture.y)        # None unless a drawn row was hit
            if i is not None:
                if hasattr(screen, "index"):
                    screen.index = i
                screen.handle(Key("ENTER"), app)
