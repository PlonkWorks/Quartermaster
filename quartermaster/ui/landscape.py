"""Native 640x480 landscape UI for the ``whisplay`` touch profile.

Sibling of :mod:`quartermaster.ui.square`'s ``SquareUI``. The landscape screens' own
``render()`` methods are hard-wired to the module-global ``gfx.W, gfx.H = 320, 170`` and
cannot draw into a larger canvas, so this class reimplements the layout at the panel's
native 640x480, reusing the same widget vocabulary (``rows``/``listing``/``paragraph``/
``details``) the screens already speak. Touch is an additive event; the keyboard
``handle(key, app)`` path is untouched and other profiles never build a ``LandscapeUI``.
"""

from quartermaster.ui.gfx import LINE, MUTED, SURFACE, SURFACE_2, TEXT, font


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

    def visible_count(self):
        """How many rows fit between ``top`` and ``bottom`` at ``row`` height."""
        return (self.bottom - self.top) // self.row

    def row_rect(self, i):
        """Pixel box ``(x0, y0, x1, y1)`` of the i-th *visible* row (0-based from the scroll top)."""
        y0 = self.top + i * self.row
        return (self.edge, y0, self.size - self.edge, y0 + self.row)

    def row_at(self, x, y):
        """Entry index under a point, accounting for scroll; ``None`` off the list.

        ``None`` when ``y`` is outside the list band, ``x`` is in the left inset or the
        right scrollbar gutter, or the point is past the last visible row slot.
        """
        if y < self.top or y >= self.bottom:
            return None
        if x < self.edge or x >= self.size - self.edge:
            return None
        offset = (y - self.top) // self.row
        if offset >= self.visible_count():
            return None
        return self.top_row + offset

    # --- chrome: tappable footer + BACK ------------------------------------

    def back_rect(self):
        """The persistent top-left BACK target (lives in the status-bar band)."""
        return (4, 6, 60, 34)

    def back_at(self, x, y):
        x0, y0, x1, y1 = self.back_rect()
        return x0 <= x <= x1 and y0 <= y <= y1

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
