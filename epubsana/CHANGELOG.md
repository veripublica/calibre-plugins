# Changelog: epubsana for calibre

## [0.2.0] - 2026-12-19

### Added

- **When the plugin updates epubsana, it links to what changed.** The plugin
  fetches new epubsana releases by itself, which often bring new repairs, but
  until now it said so only for a few seconds in the status bar. After an
  update, the repair window says "updated epubsana 0.52.0 to 0.53.0 — what's
  new", and the link opens epubsana's release notes.

## [0.1.0] - 2026-11-28

### Added

- **Repair a library book with epubsana.** Select one book and choose
  *Repair the selected book* from the epubsana button. A window lists every
  repair epubsana proposes; the safe ones are ticked, the ones that need your
  judgement are not, and selecting one shows why it is safe and what changes
  in each file. Only the repairs you tick are made. The repairs are grouped
  as *Safe* and *Check first*, and each group has its own tick box, so a book
  with a hundred findings is not ticked one line at a time.
- **More than one round.** Some defects only show once another is repaired.
  When epubsana finds more after a round, the window comes back with them,
  and your library is written once, at the end.
- **The book as it was is kept.** The repaired file replaces the EPUB in the
  same book, and the EPUB from before the first repair is kept as
  ORIGINAL_EPUB, which calibre's Restore brings back. If the book already has
  an ORIGINAL_EPUB, it is left alone and the old EPUB is kept as a data file
  instead. *Put back the EPUB from before the repair* restores either.
