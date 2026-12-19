# epubveri library for calibre

This plugin checks a whole calibre library, or the books you select, with
[epubveri](https://github.com/veripublica/epubveri), and shows which defects
recur across it. It reads the books and changes nothing. The
[epubveri plugin for Edit Book](../epubveri/README.md) is its other half:
this one tells you which books have a problem, that one what the problem is.

The report isn't a list of books. It has one row per defect, ordered by how
many books carry it, because understanding one row can fix hundreds of
books. Select a row and Show affected books filters the library to them;
double-click one to open it in Edit Book. Errors and warnings are ranked;
usage notes and epubveri's own advisories are one tick box away.

Click the epubveri library button and choose Check the whole library or
Check the selected books. The scan runs in the background, at about 0.2
seconds a book, and stopping it still shows what it found. The last two
library scans are kept, so the report comes back after a restart and you can
compare them. The same menu shows the books with no errors and the books
with no EPUB. Settings decide what a click on the button does and how many
books are checked at once.

The first scan downloads epubveri from its GitHub releases and checks it, so
it needs an internet connection; after that the plugin works offline. I
develop and test it with calibre 9.14 on macOS.

Install the zip tagged epubveri-library-v from
[Releases](https://github.com/veripublica/calibre-plugins/releases?q=epubveri-library-v&expanded=true)
with Preferences / Plugins / Load plugin from file, and add the button to a
toolbar if calibre doesn't. Releases before 0.5.4 are in
[epubveri-plugins](https://github.com/veripublica/epubveri-plugins/releases?q=calibre-library-v&expanded=true).

The detail is in [AGENTS.md](../AGENTS.md). Questions and problems are
welcome in the [MobileRead thread](https://www.mobileread.com/forums/showthread.php?t=375207)
or in [Issues](https://github.com/veripublica/calibre-plugins/issues).

The plugin is GPL-3.0-only ([LICENSE](../LICENSE)), as it must be, since it
imports calibre. epubveri itself is AGPL-3.0-only; the plugin runs it as a
separate program and ships none of it.
