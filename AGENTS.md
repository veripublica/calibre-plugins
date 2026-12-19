# AGENTS.md — calibre-plugins

Detail for anyone, person or code agent, working in this repository. The
README is the short version for people; this file is the one to keep true at
every release.

## Scope

This repository holds the calibre plugins for the veripublica EPUB tools, one
folder per tool. What is learned about calibre once (its plugin API,
packaging, icons, settings, background jobs) serves every plugin here.

| Folder | Plugin | Tool it runs | Tag | MobileRead thread |
|---|---|---|---|---|
| `epubveri/` | epubveri for calibre (Edit Book tool) | [epubveri](https://github.com/veripublica/epubveri), an EPUB validator | `epubveri-vX.Y.Z` | [375293](https://www.mobileread.com/forums/showthread.php?t=375293) |
| `epubveri-library/` | epubveri library for calibre (library action) | epubveri | `epubveri-library-vX.Y.Z` | [375207](https://www.mobileread.com/forums/showthread.php?t=375207) |
| `kepubverto/` | kepubverto for calibre | [kepubverto](https://github.com/veripublica/kepubverto), EPUB to KEPUB for Kobo | `kepubverto-vX.Y.Z` | [375915](https://www.mobileread.com/forums/showthread.php?t=375915) |
| `epubsana/` | epubsana for calibre | [epubsana](https://github.com/veripublica/epubsana), EPUB repair | `epubsana-vX.Y.Z` | [376411](https://www.mobileread.com/forums/showthread.php?t=376411) |

The two epubveri plugins moved here from
[epubveri-plugins](https://github.com/veripublica/epubveri-plugins) (a plain
copy of `plugins/calibre/` and `plugins/calibre-library/` at `937d3e5`; their
history stays there, under the tags `calibre-v…` and `calibre-library-v…`).
Unchanged for users: plugin names (`epubveri`, `epubveri library`), import
names, `JSONConfig` keys (`plugins/epubveri`, `plugins/epubveri_library`), data
folders (`epubveri-data`, `epubveri-library-data`), zip names, MobileRead
threads, and version numbers, which continue. Both are in calibre's plugin
index, which installs the first `.zip` on each thread's first post. The root `icon.py` of the old repository
became each plugin's `make_icon.py`, geometry unchanged.

All three plugins ask for their icon with `get_icons('plugin.png', PLUGIN_NAME)`
(injected by calibre's zip loader), so a user's
`<config>/resources/images/<plugin name>/plugin.png` replaces it (measured in
calibre 9.18). The library plugin's setting `button` (`menu`, the default;
`selection`; `library`, which always asks) decides what the body of its
toolbar button does; the arrow always opens the menu.

Each plugin updates its tool by itself, so a calibre user would never hear of
a release. After an automatic update, the plugin says so once, on the run
that updated: "updated <tool> A to B — what's new", the link going to
`https://github.com/veripublica/<tool>/releases` (every release's notes,
newest first, so an update that skipped versions is covered). `note_html` in
`install.py` (`_note_html` in epubveri's `main.py`) builds it; a first
install or a reinstall gets no link. It appears in epubveri's results panel
under the summary (or in the message for a clean book), in epubveri
library's report window, in kepubverto's conversion report, and in
epubsana's first repair window (or the message when nothing is proposed).

What a plugin here does not do:

- **It does not contain the tool it runs.** It downloads the tool's binary
  from that tool's GitHub release, verifies it against the release's
  `SHA256SUMS.txt`, and runs it as a separate program, reading its JSON
  envelope. No binary is ever shipped in a plugin zip. The tools are
  AGPL-3.0-only; the plugins are GPL-3.0-only (they import
  calibre, which is GPL-3), and running a separate program keeps the two
  apart.
- **It never judges the book itself.** Outcomes and reasons are the tool's. A
  wrong conversion belongs in the tool's issue tracker.
- **It does not go through calibre's conversion pipeline.** That pipeline
  parses a book into calibre's own model and writes it out again before an
  output plugin sees it, which is what the tools exist to avoid. A plugin here
  is a library action that hands the tool the file stored in the library.
- **It shares no code with the other plugins.** Each folder carries its own
  copy of what it needs (`client/`, `build.py`, `tests/`), so auditing a
  plugin means reading one folder. A fix in one plugin's `client/` may have to
  be made in another by hand.

## kepubverto for calibre

### What it does

A GUI plugin (`InterfaceActionBase`, action `KepubvertoAction`). For each
selected book it reads the stored EPUB (`db.format_abspath(id, 'EPUB')`), runs
kepubverto on it into a fresh temporary folder, and adds the result to the
book as calibre's `KEPUB` format with `db.add_format(..., run_hooks=False)`,
so no file-type plugin changes it on the way in. The EPUB is only ever read.

The command for one book (`client/runner.py`, `command()`):

```
kepubverto -i <book.epub> -o <tmp>/book.kepub.epub --format json [--hyphens auto|none] [--css <value>]
```

`-f` is never passed: the output path is always new. Timeout 300 s per book.

The menu (both halves of the toolbar button open it):

- Convert the selected books to KEPUB
- Convert the whole library to KEPUB (its own menu section; always asks,
  naming the whole library and the number of books, with No as the default
  button; a selection of more than 20 books also asks, with Yes as default)
- Save the KEPUB as .kepub.epub…
- Show the last report
- Clear the marks it left
- Stop the running conversion
- Settings

The action is kept out of the device toolbar, device menus and search bar:
the selection is read from `library_view`, which still holds the library's
selection while a device view is showing.

### The run

- **A `ThreadedJob`** (`kepubverto_convert`): one line in the Jobs panel, a
  progress bar, a log and a cancel button. One run at a time.
- **The callback is wrapped in `Dispatcher`**, built on the GUI thread,
  because `ThreadedJob` calls it on the worker thread.
- **Stop goes through `job_manager.kill_job`.** A killed job still calls the
  callback with what the worker returned, so a cancelled run keeps the books
  already converted, in the library and in the report. A cancel takes effect
  between books.
- **The binary is resolved on the GUI side before the job starts**, so a
  long run never has its executable replaced halfway.
- **One kepubverto process per book, several at once** (a thread pool that
  only runs kepubverto). Only the job's own thread touches the report and the
  library. Workers: physical cores less two, at least one, and no more than
  the number of books; the setting can lower it.
- **The library is fixed for the run.** The worker holds the `new_api` it
  was started with, so switching libraries mid-run cannot send formats to the
  wrong one. A library switch drops the last report.

### Outcomes

One per book, in this order in the report:

| Outcome | When |
|---|---|
| Not converted (`failed`) | Exit 2 with `inputs[0].status: "error"`, a refusal with no envelope (its stderr is shown as it is), a timeout, no file written, or the KEPUB could not be added. |
| Converted, some documents left as they were (`partly`) | Exit 1: the book was written, some documents were copied byte for byte without spans. Each is a row detail with its container path. The KEPUB is added. |
| Skipped: no EPUB (`no epub`) | No EPUB format, or its file is missing. |
| Skipped: has a KEPUB (`has kepub`) | The book has a KEPUB and replacing is off. |
| Already a KEPUB (`already`) | `converted == 0` and `already_converted > 0`. kepubverto recognises its own output, kepubify's and calibre's by the `koboSpan` markup. Nothing is added. |
| Converted (`converted`) | Added. |

Every requested book gets a row; nothing is skipped silently. When all books
are clean the status bar says so; otherwise the report opens. *Show in
library* marks the selected rows (or, with none, every book not cleanly
converted) with the mark `kepubverto` and searches `marked:"=kepubverto"`.
*Clear the marks* removes only that mark. *Copy* puts tab-separated text on
the clipboard with the date, kepubverto and plugin versions, options, calibre
version and system.

### The envelope

kepubverto's `--format json`, as of 0.3.0 (`client/envelope.py`). The plugin
reads `tool_version`, and of `inputs[0]`: `status`, `error`, `output`,
`summary` (`documents`, `converted`, `already_converted`, `nothing_to_do`,
`left_alone`, `spans`) and `items` (one per document left as it was:
`code`, `severity`, `location`, `message`).

**stdout is parsed first, whatever the exit code.** Exit 2 can carry an
envelope (the book could not be read or written). Only a refusal (a `--css`
value, an output that exists) and a usage error leave stdout empty; then
stderr is the message.

### The binary

`client/binary.py` and `install.py`.

- **Where:** `<calibre config>/plugins/kepubverto-data/`, with an
  `install.json` record beside it. The name differs from the prefs file
  (`plugins/kepubverto.json`) on purpose. If the name is taken by a non-folder,
  the plugin says so and installs nothing.
- **What:** `kepubverto-<target>.tar.gz` (Linux, macOS) or `.zip` (Windows)
  from `https://github.com/veripublica/kepubverto/releases/latest/download/`,
  plus `SHA256SUMS.txt`. Targets: `aarch64`/`x86_64` × `apple-darwin`,
  `pc-windows-msvc`, `unknown-linux-gnu` (gnu, not musl). Inside each archive
  is one folder holding the binary; it is found by name, not by path.
  No GitHub API call is made.
- **Checks:** the archive against `SHA256SUMS.txt` (exact asset name) before
  extracting; extraction refuses members that would land outside the folder,
  absolute paths and links; the binary's own SHA-256 is recorded and checked
  before every run, and a changed binary is not run; `kepubverto -V` must
  report **0.3.0 or newer** (`MIN_CONVERTER_VERSION`, the first release with
  `--css`).
- **Updates:** at most once an hour, at the start of a run, never during one.
  The check compares the release's checksum for this platform with the
  recorded one, so it also catches an archive re-uploaded under the same tag.
  Timeout 5 s; offline or rate-limited, the copy already installed is used. A
  month without a successful check adds one line to the report.
- **First run** needs the network; after that the plugin works offline.

### Settings

`JSONConfig('plugins/kepubverto')`. The keys never change.

| Key | Default | Meaning |
|---|---|---|
| `hyphens` | `''` | `''`: `--hyphens` not passed (the book decides); `auto`; `none`. |
| `css` | `''` | One `--css` value, added after kepubverto's rules. kepubverto refuses CSS that refers to a file, has `@font-face`, or would add an epubveri finding. |
| `replace_existing` | `False` | Whether a book with a KEPUB gets a new one. Off, because an existing KEPUB may have been made on purpose. |
| `workers` | `0` | Books at once. 0 is automatic (see above); the maximum is physical cores less two. |
| `autoupdate` | `True` | Check for a newer kepubverto. Off, an old binary below the minimum is refused with a message. |

Only options a kepubverto release has are offered.

### Save the KEPUB as .kepub.epub

calibre names the `KEPUB` format `.kepub` in the library and in its Save to
disk; its KoboTouch driver already restores `.kepub.epub` on the device
(`KOBO.filename_callback`). Renaming the format would break the driver, so the
plugin offers a separate save instead: the selected books' KEPUBs to a folder,
as `<title> - <authors>.kepub.epub` (sanitized, stem cut at 150 characters),
never overwriting (`(2)`, `(3)`…).

### Why not calibre's own KEPUB

calibre 9.17 has a built-in `KEPUB Output` conversion plugin, and the
KoboTouch driver converts on send with the same module
(`calibre.ebooks.oeb.polish.kepubify`). The output plugin runs calibre's
conversion pipeline first. On one valid book (Emma), *Convert books → KEPUB*
in calibre 9.17 produced 61 errors in epubveri 0.33.0 and epubcheck 5.4.0, all
OPF-014 (`kobo.js` used but not declared); the plugin's KEPUB of the same book
had none, and was byte-identical to kepubverto's direct output. One book is an
example, not a measurement of the output plugin.

### Compatibility

Developed and tested on calibre 9.21 on macOS. `minimum_calibre_version` is
6.0 because `qt.core` arrived with calibre 6; it is not a claim about testing.
Platforms: Windows, macOS, Linux, wherever a kepubverto build exists.

### Icon

`plugin.png`: the k of KF Libron Bold (Nico Verbruggen,
[libron](https://github.com/nicoverbruggen/libron), SIL Open Font License 1.1)
on the calibre book, in the family's yellow. `make_icon.py` draws it from the
glyph outline; no font is in the plugin. A user's own
`<config>/resources/images/kepubverto/plugin.png` replaces it.

## epubsana for calibre

### What it does

It repairs one library book with epubsana: the defects epubveri reports
where there is exactly one correct repair that keeps the content as it is.
Unlike the other plugins it **changes a book**, so the reader sees every
repair before it is made, and the book as it was is kept.

Menu (the toolbar button and its arrow both open it):

- *Repair the selected book…*: one book selected, no repair in progress.
- *Put back the EPUB from before the repair…*: when epubsana has repaired the
  selected book.
- *Settings*.

### The rounds

1. The book's EPUB is copied to a temporary folder and hashed. epubsana plans
   on the copy (`--dry-run --format json`), as a background job.
2. The plan window lists each proposed fix with a tick box: `auto_safe`
   ticked, `confirm_needed` not. The fixes sit under one line per tier
   (*Safe (n)*, *Check first (n)*, in plan order inside each), whose
   tristate tick box ticks or clears the whole tier: a book with a hundred
   findings is not ticked line by line, and ticking them all is still done
   with the tier's name in view. There is no tick-everything box. Selecting
   a fix shows the finding it repairs, epubsana's `rationale` and each
   file's change note.
3. epubsana applies the ticked ones (`--apply <indices> -o <tmp>`), then
   plans again on the repaired file. If it proposes more, the window comes
   back for round 2, with *Keep what is done* and *Discard everything*.
   Up to five rounds.
4. Only at the end is the library written, once, on the GUI thread.

Why rounds (measured with epubsana 0.44.0, 2026-11-28): a fatal finding hides
what is behind it. A document with an undeclared `&nbsp;` and an empty
`<title>` is proposed only the entity fix; the empty title is proposed once
the entity is repaired. Exit codes: 0 and 1 carry an envelope (1 = the book
is not valid yet); 2 carries one only when the book could not be read, and
otherwise stderr is the reason.

### What reaches the library

Thread 376411, option A (post #2), as JSWolf asked in #3:

- The repaired file replaces the EPUB in the same record (`add_format`,
  `run_hooks=False`). Metadata, annotations and device data stay with the
  book.
- The file before the **first** repair is kept once and never overwritten:
  as `ORIGINAL_EPUB` when the book has none (calibre's `save_original_format`,
  as Polish and Convert do; calibre's Restore in Book details puts it back),
  otherwise as the data file `data/epubsana/before-repair.epub`, and the
  existing ORIGINAL_EPUB is left alone. `save_original_format` itself would
  overwrite an existing ORIGINAL_EPUB, hence the check. A later repair keeps
  nothing new while that copy is still there with its recorded SHA-256.
- `data/epubsana/repairs.json` records each repair (date, plugin and
  epubsana versions, the fixes applied and reverted, SHA-256 before and
  after) and where the copy is.
- Before writing, the library EPUB is hashed again; if it changed since the
  plan, nothing is written.
- A KEPUB on the book was made from the old EPUB; the report says so.

The plugin needs calibre's data files (`add_extra_files`); without them it
says so and does not start.

*Put back* restores the kept copy: `restore_original_format` for
ORIGINAL_EPUB, or the data file copied in as the EPUB and then sent to
calibre's trash. It refuses when the copy is gone or its hash changed, and
warns when the EPUB was edited after the repair.

### The binary and settings

As kepubverto's: `<config>/plugins/epubsana-data/`, download from
`releases/latest`, checked against `SHA256SUMS.txt`, re-hashed before every
run, an update check at most hourly. Minimum epubsana 0.44.0, the first with
`data.rationale`. One setting: *Check for a newer epubsana*.

Developed and tested on calibre 9.19 on macOS, with epubsana 0.44.0.
`minimum_calibre_version` is 6.0, the first with `qt.core`; a calibre
without data files is told so and the repair does not start.

### Icon

`plugin.png`: epubsana for Sigil's plus (two round-capped strokes, 7 units)
on the calibre book, drawn by `make_icon.py`.

## epubveri for calibre

### What it does

An Edit Book tool, **Validate with epubveri**. It checks the book open in
the editor with epubveri and reports; it changes nothing. epubveri needs no
Java, answers in under a second and uses epubcheck's message ids. What is
validated is what the editor holds, unsaved edits included, not the file on
disk. Doitsu's own epubveri plugin for calibre is older; if this one
misbehaves, it is the one to fall back to.

The toolbar button validates when clicked. Its arrow opens *Validate now*,
*Show the results panel* and *epubveri settings…*. The settings are the same
page as Preferences → Plugins → epubveri → Customize, and changing one
re-lists the run already there instead of validating again.

### The results dock

The results are a dock (`objectName` `epubveri-results-dock`, which must
never change), beside Check Book and the File browser. It is built in
`create_action`, because calibre's `Main.__init__` runs `create_actions()`
before `create_docks()` and queues `restore_state` with
`QTimer.singleShot(0, …)`. So calibre remembers where the dock was put; the
plugin stores nothing. That order was checked in calibre 6.0, 7.0, 8.0 and
9.14.

The dock is hidden at startup even when the last session ended with it open
(thiago.eec and Doitsu, MobileRead 374940 #20, #21): a second deferred close
runs after `restore_state`, so the position is remembered but the visibility
is not. A panel showing findings is never closed by it. A validation brings
the dock up; **a clean book does not**, it says so in a message box. A panel
already open is refilled either way, so it never shows the previous book's
findings. While a validation runs, the status bar says what is happening.

Each row has the severity, file, line, column and message, labelled `ERROR`,
`WARNING`, `USAGE` or `ADVISORY`. Activating a row opens the file and puts
the cursor on the exact character, as Check Book does; the position within
the line is used, not shown. Rows arrive severest first, in book order
inside each severity. A column header re-sorts (severity by rank, line as a
number); the opening order is the setting `sort`: `severity` (default),
`severity-low` or `document`, the words of epubveri's `--sort`. Rows are
tinted by severity in Doitsu's colours: red for fatal and error, yellow for
warning, cyan for info, usage and advisory.

Ctrl+C copies the selected rows as tab-separated lines. The right-click menu
has *Copy*, *Copy everything*, *Select all*, *Save all rows as CSV…*, *Save
selected rows as CSV…*, *Save epubveri's full report as JSON…* (the whole
envelope, unfiltered) and *epubveri settings…*. Every CSV field is quoted.
Files are named after the book and what they hold:
`<book>-epubveri-all-57.csv`, `…-selected-3.csv`, `…-selected-line-85.csv`
for one row, `…-report-63.json`.

Only fatals, errors and warnings decide VALID or NOT VALID, as in epubcheck.
Advisories (`ADV-*`) are epubveri's own checks and never change the verdict.

### Settings

`JSONConfig('plugins/epubveri')`:

| Key | Default | Meaning |
|---|---|---|
| `autoupdate` | on | Check for a newer epubveri. Off stops every request; the line saying the copy is over a month old stays. |
| `show_usage` | on | List usage notes (epubcheck's `-u`). |
| `show_advisory` | on | List epubveri's `ADV-*` findings. |
| `sort` | `severity` | The order the panel opens in. |
| `panel_theme` | `auto` | The panel's background: follow calibre's theme, or light or dark. |
| `row_colors` | `theme` | Severity tints follow the background, or stay the pale set in both. |

All three switches are on, so out of the box calibre and Sigil report a book
the same way. A display switch makes the panel shorter, never quieter: the
summary says how many findings are not listed and where the setting is.
Neither can hide an error or a warning.

### The binary

On first use the plugin downloads the epubveri binary for the platform
(about 3 MB) from `releases/latest` and checks it against the release's
`SHA256SUMS.txt` before it runs. An update check reads 842 bytes at most
once an hour. calibre imports a plugin straight from its zip and never
unpacks it, so the binary lives in `<config>/plugins/epubveri-data/`. Not
`epubveri`: Doitsu's plugin writes its binary to a **file** of that name on
Linux and macOS. A folder of that name left by this plugin's 0.2.0 is moved
on first use.

Developed and tested on calibre 9.14 on macOS; users run it elsewhere.
`minimum_calibre_version` is 6.0, the first with `qt.core`.

## epubveri library for calibre

### What it does

A library action, **epubveri library**. It validates the whole library, or
the selected books, as a background job, and ranks **defects, not books**.
The editor plugin answers what is wrong with one book; this one answers
which books share a problem.

A list of books with an error count was built first and dropped after it was
measured on a real library: a fatal column was always empty (epubveri does
not escalate a recoverable fault); the books with the highest counts trip
one rule thousands of times, so sorting by count puts the least interesting
book first; and about half of a real library is invalid, a third of that by
one or two findings. So the report has one row per message id (message,
what it says, severity, books, findings), ordered by how many books carry
it.

Select a row and **Show affected books** marks them and filters the library
view; double-clicking a book opens it in Edit Book. The report window stays
open meanwhile. **Export…** writes the report as shown, or one row per book
and defect (book id, title, message, severity, count); both follow the
window's filter.

Every report says what it is a report of: date and time, duration, books at
once, epubveri version, plugin version, calibre, operating system and core
count. They are under the summary, at the top of both CSVs and under **Copy
→ What this scan was**.

### The menu

The toolbar button's body opens the menu by default, because nothing on it
says whether a click would check three books or three thousand. The setting
`button` (`menu`, `selection`, `library`, which asks first; JSWolf, 375207
#37) changes the body; the arrow always opens the menu.

- *Check the whole library*, *Check the selected books*.
- *Show the last report*: the last report, without re-reading a book, after
  a restart too.
- *Show books with no EPUB*: the books a scan counted but could not check.
- *Compare with the previous scan*: one row per rule, books before and
  after, and the change; rules that did not move are hidden until asked
  for. If the two scans used different epubveri versions, the window says
  so.
- *Show the books with no errors*: marks and filters to them. **No errors,
  not no findings**: most valid books carry a usage note (an NCX, an OPF 2
  guide), so "nothing reported" would be nearly empty. A book with a warning
  is in this list. Books with no EPUB or that could not be read are not.
- *Clear the marks it left*: only this plugin's marks.
- *Stop the running check*: through calibre's job manager, as the Jobs
  panel's own button does. Books in flight finish; what was found is
  reported.
- *Settings*.

Each entry is greyed out when there is nothing for it to do, and each can be
given a shortcut under Preferences → Advanced → Shortcuts (no default).
Cancelling a scan still shows what it found. Only books with an EPUB format
are checked; the others are counted and reported.

A scan takes about 0.2 s a book. Measured on 385 books: epubcheck 758 s,
epubveri 69 s (epubveri's `docs/BENCHMARK.md`).

### What the report ranks

Fatals and errors always; warnings by default. Usage notes and advisories
are fetched but not ranked by default: the table ranks defects, and a usage
note names a feature, not a fault (`CSS-028`, an `@font-face`, would top any
library). One tick box in the window adds them; the window says how many
findings the filter leaves out. A box re-sorts, never re-scans. Advisories
never change a verdict.

### Settings

`JSONConfig('plugins/epubveri_library')`, separate from the editor's:

| Key | Default | Meaning |
|---|---|---|
| `autoupdate` | on | Check for a newer epubveri, at most hourly, never during a scan. |
| `show_warning` | on | Rank warnings. |
| `show_usage` | off | Rank usage notes. |
| `show_advisory` | off | Rank advisories. |
| `button` | `menu` | What a click on the button's body does. |
| `workers` | 0 | Books validated at once; 0 is automatic, worked out from the machine and the library, keeping two cores free. |

### Saved scans

The last two whole-library scans are kept on disk, filed under calibre's id
for the library, so a report is never shown against another library's books
and two scans can be compared. A scan of selected books is shown but not
kept. The saved scans hold the titles of the books each defect was found in;
the settings page says how much is stored and can delete it. A 474-book
library takes about 20 KB compressed, an 18,000-book one under 1 MB.

### The binary

Its own copy, in `<config>/plugins/epubveri-library-data/`, with its install
record (`install.json`) beside it: downloaded from `releases/latest`,
checked against `SHA256SUMS.txt` before extraction and re-hashed before
every scan. Not shared with the editor plugin: a scan holds the binary open
for minutes, and Windows does not let a running executable be replaced, so a
shared file could be updated under a scan. Both plugins name the epubveri
version they used.

Developed and tested on calibre 9.14 on macOS; users run it elsewhere,
including on a Windows library of about 18,000 books.
`minimum_calibre_version` is 6.0, the first with `qt.core`.

## Layout

```
LICENSE                  GPL-3.0-only, copied into every zip
kepubverto/
  __init__.py            plugin declaration, PLUGIN_VERSION_TUPLE, MIN_CONVERTER_VERSION
  action.py              menu, background job, report window glue
  convert.py             the run: jobs, worker pool, outcomes, report
  results.py             the report dialog
  export.py              Save the KEPUB as .kepub.epub
  config.py              settings page and prefs
  install.py             where the binary lives, update and integrity checks
  client/                binary download and checksum, runner, envelope parser
  plugin-import-name-kepubverto.txt
  plugin.png             the icon; make_icon.py draws it
  build.py               builds the zip
  forum.py               stages the published zip for the MobileRead post
  tests/test_plugin.py
  CHANGELOG.md, README.md
epubsana/                same shape; in place of convert.py, results.py, export.py:
  repair.py              the session's rounds, writing back, the record, putting back (no Qt)
  dialog.py              the plan window
epubveri/                one main.py: the tool, the results dock, the settings page
epubveri-library/        action.py, scan.py (the job), results.py, compare.py,
                         store.py (saved scans), config.py, install.py
```

## Tests

In calibre's interpreter:

```sh
calibre-debug kepubverto/tests/test_plugin.py
```

(on macOS, `/Applications/calibre.app/Contents/MacOS/calibre-debug`). Set
`KEPUBVERTO_BINARY` to a kepubverto binary to include the tests that run the
real converter; without it they are skipped. `EPUBVERI_BINARY` and
`EPUBSANA_BINARY` do the same for the other plugins, which also
find a copy the plugin already installed in calibre's configuration folder. A release
needs them all run, none skipped.

A headless script against a throwaway library must wait about 15 s before it
exits, or calibre 9's background page counter prints tracebacks into a
temporary folder that is already gone. They are not the plugin's.

Every release also gets a round by hand in calibre with the built zip,
installed with Preferences → Plugins → Load plugin from file (never with
`calibre-customize` while calibre is open).

## Build and release

```sh
python3 kepubverto/build.py      # → dist/kepubverto/kepubverto_calibre_vX.Y.Z.zip
```

The zip has `__init__.py`, `plugin-import-name-kepubverto.txt`, `plugin.png`
and `LICENSE` at its root, and no tests, build or forum scripts, icon script,
`__pycache__`, README, CHANGELOG or binary. The epubveri zips carry their
README and CHANGELOG, as they always did.

Each plugin is released on its own, by hand; there are no workflows. The
version is `PLUGIN_VERSION_TUPLE` in the plugin's `__init__.py`, a literal
tuple because calibre's plugin index reads it with an AST parse; it is the
only version calibre users see. The tag is `<plugin>-vX.Y.Z`. The GitHub
release carries the zip and a one-line `SHA256SUMS.txt`, and its notes are the
version's `CHANGELOG.md` section. The zip is then attached to the first post
of the plugin's MobileRead thread, replacing the old one.

## Licence

GPL-3.0-only, every file (`SPDX-License-Identifier: GPL-3.0-only`). The tools
the plugins run are licensed separately.
