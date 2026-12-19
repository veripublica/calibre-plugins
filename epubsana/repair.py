# epubsana for calibre — one book's repair, from plan to library
# Copyright (C) 2026 Baris Kayadelen
# SPDX-License-Identifier: GPL-3.0-only
# See the LICENSE file at the root of this repository.
"""Repair one library book, and keep what it was.

No Qt here: the action drives it, the tests drive it with a stub library.

**The flow is rounds of plan, ask, apply, on a copy.** The book's EPUB is
copied into a temporary folder; epubsana plans on the copy (`--dry-run`),
the reader chooses, and epubsana applies exactly those (`--apply`) into a
new file. Then epubsana plans again, on the repaired file.

**Why more than one round** (measured with epubsana 0.44.0, 2026-11-28): a
fatal finding hides what is behind it. A book with an undeclared `&nbsp;`
and an empty `<title>` gets one proposal, the entity; only once the entity
is repaired does epubveri read the document far enough to report the empty
title, and the second plan proposes that. So the plugin offers the next
round in the same window, up to `MAX_ROUNDS`, and the library is written
once, at the end.

**What reaches the library**, only when the reader finishes with at least one
fix applied (thread 376411, post #2 option A, JSWolf in #3):

  * the repaired file replaces the book's EPUB, in the same record, so
    metadata, annotations and device data stay with the book;
  * the file as it was before the **first** repair is kept, once, and never
    overwritten: as ORIGINAL_EPUB when the book has none (calibre's own
    Restore in Book details brings it back), otherwise as the data file
    `data/epubsana/before-repair.epub`, leaving the other ORIGINAL_EPUB alone.
    A later repair keeps nothing new while that copy is still there, so
    the copy is always the book before epubsana touched it;
  * `data/epubsana/repairs.json` records what was done, when, by which
    epubsana, and where the copy is, with each file's SHA-256.

Before writing, the EPUB in the library is hashed again and compared with
the one the plan was made from: if it changed meanwhile, nothing is written.
"""

import io
import json
import os
import shutil
import tempfile
from datetime import datetime, timezone

from calibre_plugins.epubsana import PLUGIN_VERSION
from calibre_plugins.epubsana.client import runner
from calibre_plugins.epubsana.client.binary import sha256_of
from calibre_plugins.epubsana.client.envelope import SEVERITIES, EnvelopeError

FORMAT = 'EPUB'
ORIGINAL = 'ORIGINAL_EPUB'
KEPUB = 'KEPUB'
DATA_DIR = 'data/epubsana'
BACKUP = DATA_DIR + '/before-repair.epub'
RECORD = DATA_DIR + '/repairs.json'

#: Rounds after which the plugin stops offering more. Each round so far has
#: uncovered at most one layer; five is room for a book with several.
MAX_ROUNDS = 5

SEVERITY_LABELS = {'fatals': 'fatal', 'errors': 'error',
                   'warnings': 'warning', 'infos': 'info', 'usages': 'usage'}


class RepairError(Exception):
    """A sentence a calibre user can act on. Nothing was written."""


def _now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def counts_text(counts):
    """`2 fatal, 1 error` from `Envelope.counts(...)`; `none` when clean."""
    parts = ['%d %s' % (counts.get(key, 0), SEVERITY_LABELS[key])
             for key in SEVERITIES if counts.get(key, 0)]
    return ', '.join(parts) or 'none'


def has_data_files(db):
    """Whether this calibre can store files with a book. Without it the copy
    and the record have nowhere to go, and the plugin does not run."""
    return all(hasattr(db, name) for name in (
        'add_extra_files', 'list_extra_files', 'copy_extra_file_to',
        'remove_extra_files'))


# -- the record ---------------------------------------------------------------

def read_record(db, book_id):
    """`{"kept": {...} or None, "repairs": [...]}`; empty when there is none
    or it cannot be read."""
    empty = {'kept': None, 'repairs': []}
    try:
        names = {f.relpath for f in db.list_extra_files(book_id)}
    except Exception:                                   # noqa: BLE001
        return empty
    if RECORD not in names:
        return empty
    stream = io.BytesIO()
    try:
        db.copy_extra_file_to(book_id, RECORD, stream)
        data = json.loads(stream.getvalue().decode('utf-8'))
    except Exception:                                   # noqa: BLE001
        return empty
    if not isinstance(data, dict):
        return empty
    data.setdefault('kept', None)
    if not isinstance(data.get('repairs'), list):
        data['repairs'] = []
    return data


def write_record(db, book_id, record):
    payload = json.dumps(record, indent=1, sort_keys=True,
                         ensure_ascii=False).encode('utf-8')
    db.add_extra_files(book_id, {RECORD: io.BytesIO(payload)}, replace=True)


def _extra_sha(db, book_id, relpath):
    for extra in db.list_extra_files(book_id):
        if extra.relpath == relpath:
            return sha256_of(extra.file_path)
    return None


def kept_copy(db, book_id, record=None):
    """The copy from before the first repair, if it is still there and still
    the same file: `(where, sha256)`, or None."""
    record = read_record(db, book_id) if record is None else record
    kept = record.get('kept') or {}
    where, sha = kept.get('where'), kept.get('sha256')
    if not where or not sha:
        return None
    try:
        if where == ORIGINAL:
            path = db.format_abspath(book_id, ORIGINAL)
            actual = sha256_of(path) if path and os.path.isfile(path) else None
        else:
            actual = _extra_sha(db, book_id, where)
    except Exception:                                   # noqa: BLE001
        return None
    return (where, sha) if actual == sha else None


# -- one repair --------------------------------------------------------------

class Session(object):
    """One book's repair, from the first plan until it is written or
    discarded. Lives on the GUI side; only `plan` and `apply` run on the
    job's thread, one at a time."""

    def __init__(self, binary, book_id, title, source_path, library_id=None,
                 run=runner):
        self.binary = binary
        self.book_id = book_id
        self.title = title
        self.library_id = library_id
        self.run = run
        self.tmp = tempfile.mkdtemp(prefix='epubsana-')
        self.source_path = source_path
        #: What the plan is made from. The library file is hashed again
        #: before anything is written.
        self.source_sha = sha256_of(source_path)
        self.input = os.path.join(self.tmp, 'book.epub')
        shutil.copyfile(source_path, self.input)
        self.plans = []
        self.applied = []
        #: The newest repaired file, or None while nothing is applied.
        self.result_path = None
        self.tool_version = ''
        #: What the install said before this repair (an update, a copy over
        #: a month old), for the first window to show. Set by the action.
        self.install_note = None

    # Both run on the job's thread.

    def plan(self):
        envelope = self.run.plan(self.binary, self.input)
        if envelope.could_not_read:
            raise RepairError(envelope.error
                              or 'epubsana could not read this book')
        self.tool_version = self.tool_version or envelope.tool_version
        self.plans.append(envelope)
        return envelope

    def apply(self, indices):
        """Apply `indices` from the newest plan. The repaired file becomes the
        next round's input only if a fix stayed applied."""
        output = os.path.join(self.tmp, 'round%d.epub' % (len(self.applied) + 1))
        envelope = self.run.repair(self.binary, self.input, output, indices)
        if envelope.could_not_read:
            raise RepairError(envelope.error
                              or 'epubsana could not write the repaired book')
        self.applied.append(envelope)
        if envelope.count('applied') and os.path.isfile(output):
            self.result_path = output
            self.input = output
        return envelope

    # The rest is read on the GUI side.

    @property
    def round(self):
        """The round the newest plan belongs to, from 1."""
        return len(self.plans)

    @property
    def more_rounds(self):
        return len(self.applied) < MAX_ROUNDS

    def fixes(self, outcome):
        return [fix for envelope in self.applied
                for fix in envelope.outcome(outcome)]

    def counts_before(self):
        return self.plans[0].counts('before') if self.plans else {}

    def counts_after(self):
        """After the newest round that changed the book, or the start."""
        for envelope in reversed(self.applied):
            if envelope.count('applied'):
                return envelope.counts('after')
        return self.counts_before()

    def cleanup(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


def plan_step(session):
    """`{"plan": Envelope}` or `{"error": text}`. Never raises: it runs as a
    job, and a job that raises shows a traceback instead of a sentence."""
    try:
        return {'plan': session.plan()}
    except RepairError as exc:
        return {'error': str(exc)}
    except EnvelopeError as exc:
        return {'error': 'epubsana refused: %s' % exc}
    except Exception as exc:                            # noqa: BLE001
        return {'error': '%s: %s' % (type(exc).__name__, exc)}


def apply_step(session, indices):
    """Apply, then plan the repaired book if rounds remain. `{"applied":
    Envelope, "plan": Envelope or None}` or `{"error": text}`."""
    try:
        applied = session.apply(indices)
        plan = None
        if applied.count('applied') and session.more_rounds:
            plan = session.plan()
        return {'applied': applied, 'plan': plan}
    except RepairError as exc:
        return {'error': str(exc)}
    except EnvelopeError as exc:
        return {'error': 'epubsana refused: %s' % exc}
    except Exception as exc:                            # noqa: BLE001
        return {'error': '%s: %s' % (type(exc).__name__, exc)}


# -- writing to the library -------------------------------------------------

class Written(object):
    """What `write_back` did, for the report."""

    def __init__(self):
        self.kept = None            # where the copy went this time, or None
        self.kept_earlier = None    # where an earlier repair's copy is
        self.has_kepub = False


def _keep_before(db, book_id, current_path, current_sha, record, written):
    """Keep the file as it is now, unless the copy from an earlier repair is
    still there. Never overwrites an ORIGINAL_EPUB or an earlier copy."""
    earlier = kept_copy(db, book_id, record)
    if earlier is not None:
        written.kept_earlier = earlier[0]
        return
    if not db.has_format(book_id, ORIGINAL):
        # calibre's own call, the one Polish and Convert make. It replaces an
        # existing ORIGINAL_EPUB without asking, hence the check above.
        if not db.save_original_format(book_id, FORMAT):
            raise RepairError('the EPUB could not be kept as ORIGINAL_EPUB, '
                              'so nothing was changed')
        where = ORIGINAL
    else:
        done = db.add_extra_files(book_id, {BACKUP: current_path},
                                  replace=False)
        if not done.get(BACKUP):
            raise RepairError(
                'the book already has an ORIGINAL_EPUB and a %s, so there is '
                'nowhere to keep the EPUB before this repair. Nothing was '
                'changed.' % BACKUP)
        where = BACKUP
    record['kept'] = {'where': where, 'sha256': current_sha, 'date': _now()}
    written.kept = where


def write_back(db, session):
    """Put the repaired file into the library. Raises `RepairError`, having
    changed nothing, when it must not."""
    if session.result_path is None:
        raise RepairError('no repair was applied, so nothing was written')
    book_id = session.book_id
    current = db.format_abspath(book_id, FORMAT)
    if not current or not os.path.isfile(current):
        raise RepairError('the book no longer has an EPUB in the library, so '
                          'nothing was written')
    current_sha = sha256_of(current)
    if current_sha != session.source_sha:
        raise RepairError('the book\'s EPUB changed in the library while it '
                          'was being repaired, so nothing was written. Run '
                          'the repair again on the book as it is now.')

    written = Written()
    record = read_record(db, book_id)
    _keep_before(db, book_id, current, current_sha, record, written)
    # `run_hooks=False`: no file-type plugin gets to change the repaired file
    # on its way into the library.
    db.add_format(book_id, FORMAT, session.result_path, replace=True,
                  run_hooks=False)
    record['repairs'].append({
        'date': _now(),
        'plugin': PLUGIN_VERSION,
        'epubsana': session.tool_version,
        'sha256_before': current_sha,
        'sha256_after': sha256_of(session.result_path),
        'applied': [{'fix_id': f.fix_id, 'message': f.message}
                    for f in session.fixes('applied')],
        'reverted': [{'fix_id': f.fix_id, 'message': f.message}
                     for f in session.fixes('reverted')],
    })
    write_record(db, book_id, record)
    try:
        written.has_kepub = bool(db.has_format(book_id, KEPUB))
    except Exception:                                   # noqa: BLE001
        pass
    return written


# -- putting it back -----------------------------------------------------------

class UndoCheck(object):
    """What `undo` would do, for the question the action asks first."""

    def __init__(self, where=None, edited_since=False, reason=None):
        self.where = where
        self.edited_since = edited_since
        self.reason = reason


def check_undo(db, book_id):
    record = read_record(db, book_id)
    if not record['repairs']:
        return UndoCheck(reason='epubsana has not repaired this book')
    kept = kept_copy(db, book_id, record)
    if kept is None:
        if record.get('kept'):
            return UndoCheck(reason=(
                'the copy kept before the repair (%s) is no longer there, or '
                'has changed since, so the plugin will not use it'
                % record['kept'].get('where')))
        return UndoCheck(reason='there is no copy from before the repair')
    edited = False
    try:
        current = db.format_abspath(book_id, FORMAT)
        last = record['repairs'][-1].get('sha256_after')
        edited = bool(current and os.path.isfile(current)
                      and last and sha256_of(current) != last)
    except Exception:                                   # noqa: BLE001
        pass
    return UndoCheck(where=kept[0], edited_since=edited)


def undo(db, book_id):
    """Put back the EPUB from before the first repair. The copy stops being
    a copy: ORIGINAL_EPUB becomes the EPUB (calibre's own Restore), or the
    data file goes to calibre's trash once it is the EPUB again."""
    check = check_undo(db, book_id)
    if check.where is None:
        raise RepairError(check.reason)
    record = read_record(db, book_id)
    if check.where == ORIGINAL:
        if not db.restore_original_format(book_id, ORIGINAL):
            raise RepairError('calibre could not restore ORIGINAL_EPUB')
    else:
        tmp = tempfile.mkdtemp(prefix='epubsana-undo-')
        try:
            path = os.path.join(tmp, 'book.epub')
            with open(path, 'wb') as handle:
                db.copy_extra_file_to(book_id, check.where, handle)
            db.add_format(book_id, FORMAT, path, replace=True,
                          run_hooks=False)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        db.remove_extra_files(book_id, [check.where], permanent=False)
    record['kept'] = None
    record['repairs'].append({'date': _now(), 'plugin': PLUGIN_VERSION,
                              'undone': True})
    write_record(db, book_id, record)
    return check.where


# -- the report --------------------------------------------------------------

def report(session, written):
    """`(summary, details)`: two sentences for the window, and the full text
    for its details box, which says what produced it."""
    applied = session.fixes('applied')
    reverted = session.fixes('reverted')
    before = counts_text(session.counts_before())
    after = counts_text(session.counts_after())
    summary = ['%s: %d repair%s made. Findings before: %s; after: %s.'
               % (session.title, len(applied), '' if len(applied) == 1 else 's',
                  before, after)]
    if written.kept == ORIGINAL:
        summary.append('The EPUB as it was is kept as ORIGINAL_EPUB; '
                       'Restore in Book details puts it back.')
    elif written.kept == BACKUP:
        summary.append('The book already had an ORIGINAL_EPUB, which was '
                       'left alone; the EPUB as it was is kept as a data '
                       'file, and this plugin\'s menu puts it back.')
    elif written.kept_earlier:
        summary.append('The copy kept at the first repair (%s) still holds '
                       'the book as it was before epubsana.'
                       % written.kept_earlier)
    if reverted:
        summary.append('epubsana undid %d repair%s that made the book worse.'
                       % (len(reverted), '' if len(reverted) == 1 else 's'))
    if written.has_kepub:
        summary.append('The book\'s KEPUB was made from the EPUB before the '
                       'repair; convert it again to carry the repair.')

    lines = ['epubsana repair report', session.title, '',
             'plugin %s, epubsana %s, %d round%s'
             % (PLUGIN_VERSION, session.tool_version or '?',
                len(session.applied), '' if len(session.applied) == 1 else 's'),
             'findings before: %s' % before,
             'findings after: %s' % after, '']
    for label, fixes in (('Applied', applied), ('Undone by epubsana', reverted),
                         ('Declined', session.fixes('skipped'))):
        if not fixes:
            continue
        lines.append('%s:' % label)
        for fix in fixes:
            lines.append('  %s (%s)' % (fix.message, fix.fix_id))
            for change in fix.changes:
                lines.append('    %s: %s' % (change.path, change.note))
        lines.append('')
    return ' '.join(summary), '\n'.join(lines)
