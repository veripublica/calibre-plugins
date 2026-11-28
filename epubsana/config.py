# epubsana for calibre — preferences
# Copyright (C) 2026 Baris Kayadelen
# SPDX-License-Identifier: GPL-3.0-only
# See the LICENSE file at the root of this repository.
"""Settings. There is one, the repair tool's updates: what to repair is asked
book by book, in the plan window, and where the old file goes is not a
setting (thread 376411: the one answer, JSWolf's in #3, asked for the
ORIGINAL_EPUB way, and nobody asked for a choice).

The page follows the family's calibre lesson: short sections, one dimmed line
each, the explanation in tooltips.
"""

from calibre.utils.config import JSONConfig
from qt.core import QCheckBox, QLabel, QVBoxLayout, QWidget

#: The file is named after the plugin: `plugins/epubsana.json`.
prefs = JSONConfig('plugins/epubsana')

prefs.defaults['autoupdate'] = True

_ON_VALUES = frozenset(['yes', 'true', 'on', '1', 'y'])


def as_bool(value, default=True):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in _ON_VALUES


class ConfigWidget(QWidget):
    """Preferences / Plugins / Customize, and Settings in the plugin's menu."""

    NOTE_WIDTH = 320

    def __init__(self):
        QWidget.__init__(self)
        layout = QVBoxLayout(self)
        layout.setSpacing(4)

        self._section(layout, 'The repair tool',
                      'Downloaded on first use, checked against the release '
                      'checksums.')
        self.autoupdate = QCheckBox('Check for a newer epubsana', self)
        self.autoupdate.setToolTip(
            'At most once an hour, and only when a repair starts. Every '
            'download is verified against the release\'s SHA256SUMS.txt, and '
            'the binary is checked again before every run.')
        self.autoupdate.setChecked(as_bool(prefs.get('autoupdate')))
        layout.addWidget(self.autoupdate)
        layout.addStretch(1)

    def _section(self, layout, text, note):
        """A bold title and one dimmed line, not a `QGroupBox`."""
        heading = QLabel('<b>%s</b>' % text, self)
        caption = QLabel(note, self)
        caption.setWordWrap(True)
        caption.setMinimumWidth(self.NOTE_WIDTH)
        font = caption.font()
        font.setPointSizeF(max(9.0, font.pointSizeF() - 2.0))
        caption.setFont(font)
        caption.setStyleSheet('color: palette(mid);')
        layout.addWidget(heading)
        layout.addWidget(caption)

    def save_settings(self):
        prefs['autoupdate'] = self.autoupdate.isChecked()
