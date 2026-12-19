# epubveri for calibre

This plugin checks the book open in calibre's Edit Book against the EPUB
specification with [epubveri](https://github.com/veripublica/epubveri). It
needs no Java, answers in under a second, and uses epubcheck's message ids,
so the results look familiar. It reads the book and changes nothing.

Click Validate with epubveri in the Edit Book toolbar. The results open in a
panel beside Check Book, one row per finding, severest first. Double-click a
row and the cursor goes to that spot in the file. What gets checked is what
the editor holds, unsaved edits included. A clean book only gets a message,
not the panel. calibre remembers where you put the panel, and it stays
hidden until you validate.

Ctrl+C copies the rows you select. A right-click saves them as CSV, or saves
epubveri's full report as JSON, which is the file to attach when a finding
looks wrong. The settings are under the arrow next to the button: usage
notes, epubveri's own advisory checks, the order the panel opens in, and its
colours.

The first validation downloads epubveri from its GitHub releases and checks
it, so it needs an internet connection; after that the plugin works offline.
I develop and test it with calibre 9.21 on macOS. Doitsu's epubveri plugin
for calibre is older; if this one misbehaves, try that one.

Install the zip tagged epubveri-v from
[Releases](https://github.com/veripublica/calibre-plugins/releases?q=epubveri-v&expanded=true)
with Preferences / Plugins / Load plugin from file, then restart calibre.
Releases before 0.4.6 are in
[epubveri-plugins](https://github.com/veripublica/epubveri-plugins/releases?q=calibre-v&expanded=true).

The detail is in [AGENTS.md](../AGENTS.md). Questions and problems are
welcome in the [MobileRead thread](https://www.mobileread.com/forums/showthread.php?t=375293)
or in [Issues](https://github.com/veripublica/calibre-plugins/issues); a
wrong finding belongs in [epubveri's](https://github.com/veripublica/epubveri/issues).

The plugin is GPL-3.0-only ([LICENSE](../LICENSE)), as it must be, since it
imports calibre. epubveri itself is AGPL-3.0-only; the plugin runs it as a
separate program and ships none of it.
