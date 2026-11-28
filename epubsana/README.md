# epubsana for calibre

This plugin repairs a book in your calibre library with
[epubsana](https://github.com/veripublica/epubsana). epubsana fixes the
defects epubveri reports where there is exactly one correct repair that keeps
the content as it is, and leaves everything else alone.

Select one book, click the epubsana button and choose Repair the selected
book. A window lists the repairs epubsana proposes. The safe ones are ticked;
the ones that need your judgement are not, and selecting one shows why the
repair is safe and what changes in each file. The repairs are grouped as
Safe and Check first, and a group's tick box ticks or clears all of it. Only
the repairs you tick are made. Some defects only show once another is
repaired, so when epubsana finds more, the window comes back with them. Nothing is written to your library
until you finish.

The repaired file replaces the book's EPUB, so metadata, annotations and
what your reader keeps stay with the book. The EPUB as it was before the
first repair is kept as ORIGINAL_EPUB, and calibre's Restore in Book details
brings it back. If the book already has an ORIGINAL_EPUB, the plugin leaves
it alone and keeps the old EPUB as a data file; Put back the EPUB from before
the repair, in the plugin's menu, restores either.

The first repair downloads epubsana from its GitHub releases and checks it,
so it needs an internet connection; after that the plugin works offline. I
develop and test it with calibre 9.19 on macOS.

The detail is in [AGENTS.md](../AGENTS.md). Questions and problems are
welcome in the [MobileRead thread](https://www.mobileread.com/forums/showthread.php?t=376411)
or in [Issues](https://github.com/veripublica/calibre-plugins/issues).

The plugin is GPL-3.0-only ([LICENSE](../LICENSE)). epubsana itself is
AGPL-3.0-only or commercial; the plugin runs it as a separate program and
ships none of it.
