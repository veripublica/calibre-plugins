# epubsana for calibre — plugin declaration
# Copyright (C) 2026 Baris Kayadelen
# SPDX-License-Identifier: GPL-3.0-only
# See the LICENSE file at the root of this repository.
#
# GPL-3.0-only: this plugin imports calibre's own modules at runtime, and
# calibre is GPL-3.

from calibre.customize import InterfaceActionBase

#: Checked free on 2026-11-28 against calibre's plugin index (287 plugins).
#: The name is also the prefs file (`plugins/epubsana.json`), so it is never
#: renamed.
PLUGIN_NAME = 'epubsana'
#: A literal tuple: calibre's plugin index reads it with an AST parse, and a
#: release that forgets to bump it is invisible as an update.
PLUGIN_VERSION_TUPLE = (0, 1, 0)
PLUGIN_VERSION = '.'.join(str(part) for part in PLUGIN_VERSION_TUPLE)

#: The oldest epubsana this plugin runs: 0.44.0 is the first release whose
#: JSON items carry `data.rationale` (epubsana's note, 2026-11-23), which the
#: plan window shows beside each fix.
MIN_REPAIRER_VERSION = (0, 44, 0)


class EpubsanaPlugin(InterfaceActionBase):
    """Registers the library-view action. One `Plugin` subclass per zip:
    calibre's loader keeps only the first one it finds."""

    #: calibre's identity key for the action (`gprefs['action-layout-*']`
    #: stores it). Change the caption, never this.
    name = PLUGIN_NAME
    version = PLUGIN_VERSION_TUPLE
    author = 'Baris Kayadelen (veripublica)'
    supported_platforms = ['windows', 'osx', 'linux']
    #: One line, like calibre's own entries, and without the plugin's name.
    description = ('Repair the defects epubveri reports in an EPUB, showing '
                   'each repair before it is made')
    #: `qt.core` arrived with calibre 6, so 6.0 is the oldest release this
    #: can load on. Not a claim about what has been tested. A calibre without
    #: data files (`add_extra_files`) is told so and the repair does not
    #: start: the record and one of the two places for the kept copy need
    #: them.
    minimum_calibre_version = (6, 0, 0)

    #: Kept in its own module so calibre's command-line tools can load this
    #: file without Qt.
    actual_plugin = 'calibre_plugins.epubsana.action:EpubsanaAction'

    #: `config_widget` alone does not open the settings page: Preferences /
    #: Plugins / Customize asks `is_customizable()` first, and the base class
    #: answers through the other mechanism (`customization_help`).
    def is_customizable(self):
        return True

    def config_widget(self):
        from calibre_plugins.epubsana.config import ConfigWidget
        return ConfigWidget()

    def save_settings(self, config_widget):
        config_widget.save_settings()
