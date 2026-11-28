# epubsana for calibre — client for the epubsana repair tool
# Copyright (C) 2026 Baris Kayadelen
# SPDX-License-Identifier: GPL-3.0-only
# See the LICENSE file at the root of this repository.
"""This plugin's client for the epubsana binary.

`binary.py` is kepubverto for calibre's, with the names changed; the envelope
parser and the runner follow sigil-plugins' epubsana client. It talks to
epubsana as a **subprocess over its documented JSON envelope**, and never
links it. That keeps the licences apart (epubsana is AGPL-3.0-only OR
commercial; this plugin is GPL-3.0-only), and it is why no epubsana binary is
shipped inside the plugin zip: the user's machine fetches it from the
project's own releases and verifies it.
"""

from .envelope import Envelope, EnvelopeError, Fix, parse_envelope
from .runner import RepairerNotFound

__all__ = [
    "Envelope",
    "EnvelopeError",
    "Fix",
    "parse_envelope",
    "RepairerNotFound",
]
