"""Native 640x480 landscape UI for the ``whisplay`` touch profile.

Sibling of :mod:`quartermaster.ui.square`'s ``SquareUI``. The landscape screens' own
``render()`` methods are hard-wired to the module-global ``gfx.W, gfx.H = 320, 170`` and
cannot draw into a larger canvas, so this class reimplements the layout at the panel's
native 640x480, reusing the same widget vocabulary (``rows``/``listing``/``paragraph``/
``details``) the screens already speak. Touch is an additive event; the keyboard
``handle(key, app)`` path is untouched and other profiles never build a ``LandscapeUI``.
"""

from quartermaster.ui.gfx import font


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
