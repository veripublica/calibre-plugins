# epubsana for calibre — tests
# Copyright (C) 2026 Baris Kayadelen
# SPDX-License-Identifier: GPL-3.0-only
# See the LICENSE file at the root of this repository.
"""Run these inside calibre's own interpreter, which is where the plugin runs:

    /Applications/calibre.app/Contents/MacOS/calibre-debug \\
        epubsana/tests/test_plugin.py

The tests that run the real repair tool need an epubsana binary: set
`EPUBSANA_BINARY`, or let the plugin install its own copy first. Without one
they are skipped, and the run says so.

**The library is a real one**, created in a temporary folder with calibre's
own `LibraryDatabase`: ORIGINAL_EPUB, Restore and data files are calibre's
behaviour, and a stub would only test what the stub's author believed about
them. The run waits 15 s before exiting when it opened one, or calibre 9's
background page counter prints tracebacks into a folder already deleted.

**What these tests cannot see**: the toolbar, the Jobs panel, the plan
window being clicked. Every real defect in the family's calibre plugins was
found by a person clicking in calibre. Add a test each time that happens.
"""

import io
import json
import os
import shutil
import sys
import tempfile
import time
import types
import unittest
import zipfile

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
PLUGIN_DIR = os.path.dirname(TESTS_DIR)
ROOT = os.path.dirname(PLUGIN_DIR)

# Point `calibre_plugins.epubsana` at the working tree and run the real
# `__init__.py` into it: an empty stand-in lacks module-level constants and
# produces failures production never has.
_pkg = sys.modules.setdefault('calibre_plugins',
                              types.ModuleType('calibre_plugins'))
if not hasattr(_pkg, '__path__'):
    _pkg.__path__ = []
_sub = types.ModuleType('calibre_plugins.epubsana')
_sub.__path__ = [PLUGIN_DIR]
_sub.__file__ = os.path.join(PLUGIN_DIR, '__init__.py')
sys.modules['calibre_plugins.epubsana'] = _sub
with open(_sub.__file__, encoding='utf-8') as _handle:
    exec(compile(_handle.read(), _sub.__file__, 'exec'), _sub.__dict__)

import calibre_plugins.epubsana.config as cfg               # noqa: E402
import calibre_plugins.epubsana.install as install          # noqa: E402
import calibre_plugins.epubsana.repair as repair            # noqa: E402
from calibre_plugins.epubsana.client import binary as bin_mod  # noqa: E402
from calibre_plugins.epubsana.client import runner          # noqa: E402
from calibre_plugins.epubsana.client.envelope import (      # noqa: E402
    EnvelopeError, parse_envelope)

# -- books -------------------------------------------------------------------

OPF = """<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="id">urn:uuid:12345678-1234-1234-1234-123456789abc</dc:identifier>
    <dc:title>T</dc:title><dc:language>en</dc:language>
    <meta property="dcterms:modified">2020-01-01T00:00:00Z</meta>
  </metadata>
  <manifest>
    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
    <item id="ch1" href="Text/ch1.xhtml" media-type="application/xhtml+xml"/>
  </manifest>
  <spine><itemref idref="ch1"/></spine>
</package>"""
NAV = ('<?xml version="1.0" encoding="utf-8"?>\n<html xmlns="http://www.w3.org/1999/xhtml" '
       'xmlns:epub="http://www.idpf.org/2007/ops"><head><title>T</title></head><body>'
       '<nav epub:type="toc"><ol><li><a href="Text/ch1.xhtml">Chapter One</a></li></ol></nav>'
       '</body></html>')
#: An undeclared entity (a fatal) that hides an empty <title> (an error):
#: epubsana 0.44.0 proposes the entity first, and the title only once the
#: entity is repaired (measured 2026-11-28).
CH1_TWO_LAYERS = ('<?xml version="1.0" encoding="utf-8"?>\n<html xmlns="http://www.w3.org/1999/xhtml">'
                  '<head><title></title></head>'
                  '<body><p>One&nbsp;sentence &mdash; another.</p></body></html>')
CONTAINER = ('<?xml version="1.0"?>\n<container version="1.0" '
             'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
             '<rootfile full-path="OEBPS/content.opf" '
             'media-type="application/oebps-package+xml"/></rootfiles></container>')


def build_epub(path, chapter=CH1_TWO_LAYERS, marker=''):
    """`marker` makes otherwise equal books differ by a byte."""
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(zipfile.ZipInfo('mimetype'), 'application/epub+zip',
                    compress_type=zipfile.ZIP_STORED)
        for name, text in (('META-INF/container.xml', CONTAINER),
                           ('OEBPS/content.opf', OPF),
                           ('OEBPS/nav.xhtml', NAV),
                           ('OEBPS/Text/ch1.xhtml', chapter + marker)):
            zf.writestr(name, text)
    return path


def read(path):
    with open(path, 'rb') as handle:
        return handle.read()


def real_binary():
    """An epubsana to run: `EPUBSANA_BINARY`, or the plugin's own copy."""
    candidates = [os.environ.get('EPUBSANA_BINARY')]
    try:
        candidates.append(install.binary_path())
    except Exception:                                   # noqa: BLE001
        pass
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


# -- envelopes ---------------------------------------------------------------

def fix_item(index, fix_id='fix.html_entities', tier='auto_safe',
             outcome='proposed', message=None, rationale='Safe because.'):
    return {'type': 'fix', 'outcome': outcome, 'code': 'RSC-016',
            'rule': 'htm.entity.undeclared', 'severity': 'fatal',
            'location': 'OEBPS/Text/ch1.xhtml',
            'message': message or 'Fix %d' % index,
            'data': {'index': index, 'fix_id': fix_id, 'tier': tier,
                     'rationale': rationale,
                     'changes': [{'path': 'OEBPS/Text/ch1.xhtml',
                                  'note': 'replace &nbsp; -> x'}]}}


def envelope_doc(items=(), status='problems', before=None, after=None,
                 error=None, version='0.44.0+17ec64d'):
    before = before or {'fatals': 2}
    after = after or before
    summary = {}
    for key in ('fatals', 'errors', 'warnings', 'infos', 'usages'):
        summary['%s_before' % key] = before.get(key, 0)
        summary['%s_after' % key] = after.get(key, 0)
    items = list(items)
    for outcome in ('applied', 'skipped', 'proposed', 'reverted'):
        summary[outcome] = sum(1 for i in items if i['outcome'] == outcome)
    book = {'path': 'book.epub', 'status': status, 'items': items}
    if error is None:
        book['summary'] = summary
    else:
        book['error'] = error
    return {'tool': 'epubsana', 'tool_version': version, 'convention': '0.7',
            'status': status, 'inputs': [book]}


class FakeRun(object):
    """Stands in for `client.runner`. `plans` is consumed one per plan call;
    `repair` copies the input to the output (unless told the fixes were all
    reverted) and answers with `applied` set on the chosen indices."""

    def __init__(self, plans, revert=False):
        self.plans = list(plans)
        self.revert = revert
        self.calls = []

    def plan(self, binary, epub_path):
        self.calls.append(('plan', epub_path))
        return parse_envelope(json.dumps(self.plans.pop(0)))

    def repair(self, binary, epub_path, output_path, indices):
        self.calls.append(('repair', epub_path, output_path, list(indices)))
        outcome = 'reverted' if self.revert else 'applied'
        items = [fix_item(i, outcome=outcome) for i in indices]
        if not self.revert:
            with open(output_path, 'wb') as handle:
                handle.write(read(epub_path) + b'+')
        return parse_envelope(json.dumps(envelope_doc(
            items, before={'fatals': 2}, after={'errors': 1})))


# -- the library ---------------------------------------------------------------

_LIBRARY_OPENED = [False]


class Library(object):
    """A throwaway calibre library with one book in it.

    Formats go in with `run_hooks=False`, as calibre's own
    `save_original_format` adds them: with hooks, `add_format` takes the
    format from the file's extension, and a `.epub` added as KEPUB or
    ORIGINAL_EPUB replaces the EPUB instead (measured, calibre 9.19)."""

    def __init__(self):
        from calibre.ebooks.metadata.book.base import Metadata
        from calibre.library import db as library_db
        self.folder = tempfile.mkdtemp(prefix='epubsana-test-lib-')
        self.files = tempfile.mkdtemp(prefix='epubsana-test-files-')
        self.legacy = library_db(self.folder)
        self.db = self.legacy.new_api
        _LIBRARY_OPENED[0] = True
        self.book_id = self.db.create_book_entry(Metadata('Two Layers', ['A']))
        self.first = build_epub(os.path.join(self.files, 'first.epub'))
        self.db.add_format(self.book_id, 'EPUB', self.first, run_hooks=False)

    def epub(self, fmt='EPUB'):
        path = self.db.format_abspath(self.book_id, fmt)
        return read(path) if path else None

    def extra(self):
        return {f.relpath for f in self.db.list_extra_files(self.book_id)}

    def session(self, run):
        path = self.db.format_abspath(self.book_id, 'EPUB')
        return repair.Session('/no/binary', self.book_id, 'Two Layers', path,
                              library_id=self.db.library_id, run=run)

    def repaired_once(self):
        """One round, one fix, written."""
        run = FakeRun([envelope_doc([fix_item(1)])])
        session = self.session(run)
        session.plan()
        session.apply([1])
        written = repair.write_back(self.db, session)
        session.cleanup()
        return written

    def close(self):
        try:
            self.legacy.close()
        except Exception:                               # noqa: BLE001
            pass
        shutil.rmtree(self.folder, ignore_errors=True)
        shutil.rmtree(self.files, ignore_errors=True)


class LibraryTest(unittest.TestCase):

    def setUp(self):
        self.lib = Library()

    def tearDown(self):
        self.lib.close()


# -- tests -------------------------------------------------------------------

class EnvelopeTests(unittest.TestCase):

    def test_a_plan(self):
        env = parse_envelope(json.dumps(envelope_doc(
            [fix_item(1), fix_item(2, 'fix.empty_title', 'confirm_needed')])))
        self.assertEqual([f.index for f in env.outcome('proposed')], [1, 2])
        self.assertTrue(env.fixes[0].auto_safe)
        self.assertFalse(env.fixes[1].auto_safe)
        self.assertEqual(env.fixes[0].rationale, 'Safe because.')
        self.assertEqual(env.fixes[0].changes[0].path, 'OEBPS/Text/ch1.xhtml')
        self.assertEqual(env.counts('before')['fatals'], 2)
        self.assertEqual(env.version, '0.44.0')

    def test_a_missing_rationale_is_empty(self):
        item = fix_item(1)
        del item['data']['rationale']
        env = parse_envelope(json.dumps(envelope_doc([item])))
        self.assertEqual(env.fixes[0].rationale, '')

    def test_exit_2_with_an_envelope_is_read_not_raised(self):
        env = parse_envelope(json.dumps(envelope_doc(
            status='error', error='cannot read book.epub: not a zip')),
            b'', 2)
        self.assertTrue(env.could_not_read)
        self.assertIn('not a zip', env.error)

    def test_a_refusal_raises_with_stderr_as_it_is(self):
        with self.assertRaises(EnvelopeError) as caught:
            parse_envelope(b'', b'error: --apply selector(s) matched no '
                           b'proposed fix: 99.\n', 2)
        self.assertIn('matched no proposed fix: 99', str(caught.exception))


class RunnerTests(unittest.TestCase):

    def test_the_command_lines(self):
        self.assertEqual(runner.plan_command('/b', 'in.epub'),
                         ['/b', '-i', 'in.epub', '--dry-run', '--format',
                          'json'])
        self.assertEqual(runner.apply_command('/b', 'in.epub', 'out.epub',
                                              [1, 3]),
                         ['/b', '-i', 'in.epub', '-o', 'out.epub', '--apply',
                          '1,3', '--format', 'json'])

    def test_no_force_ever(self):
        for cmd in (runner.plan_command('/b', 'x'),
                    runner.apply_command('/b', 'x', 'y', [1])):
            self.assertNotIn('-f', cmd)
            self.assertNotIn('-y', cmd)

    def test_a_missing_binary_is_reported_as_missing(self):
        with self.assertRaises(runner.RepairerNotFound):
            runner.plan('/no/such/epubsana', 'x.epub')


class BinaryTests(unittest.TestCase):

    def test_asset_names_match_the_release(self):
        """The names on v0.44.0 (gh release view, 2026-11-28), less the musl
        four this plugin does not use."""
        published = {
            'epubsana-aarch64-apple-darwin.tar.gz',
            'epubsana-x86_64-apple-darwin.tar.gz',
            'epubsana-aarch64-pc-windows-msvc.zip',
            'epubsana-x86_64-pc-windows-msvc.zip',
            'epubsana-aarch64-unknown-linux-gnu.tar.gz',
            'epubsana-x86_64-unknown-linux-gnu.tar.gz',
        }
        ours = {bin_mod.asset_name(t) for t in set(bin_mod._TARGETS.values())}
        self.assertEqual(ours, published)

    def test_parse_version_drops_build_metadata(self):
        self.assertEqual(bin_mod.parse_version('epubsana 0.44.0+17ec64d'),
                         (0, 44, 0))

    def test_the_binary_file_name(self):
        self.assertIn(bin_mod.binary_filename(), ('epubsana', 'epubsana.exe'))


class InstallTests(unittest.TestCase):

    def test_an_update_links_to_what_changed(self):
        """The plugin updates epubsana by itself, so the note is where a calibre
        user hears of a release; it links every release's notes, newest first,
        which covers an update that skipped versions."""
        html = install.note_html('updated epubsana 0.1.0 to 0.2.0')
        self.assertIn('updated epubsana 0.1.0 to 0.2.0', html)
        self.assertIn('href="https://github.com/veripublica/epubsana/releases"',
                      html)
        for quiet in ('installed epubsana', 'reinstalled epubsana 0.2.0'):
            self.assertNotIn('<a ', install.note_html(quiet), quiet)
        self.assertIsNone(install.note_html(None))
        self.assertIn('&lt;b&gt;', install.note_html('a copy <b> old'))

    def test_the_data_folder_name(self):
        self.assertEqual(os.path.basename(install.data_dir(create=False)),
                         'epubsana-data')

    @unittest.skipIf(os.name == 'nt', 'uses a shell script as the binary')
    def test_a_binary_without_rationale_is_refused(self):
        folder = tempfile.mkdtemp()
        try:
            fake = os.path.join(folder, 'epubsana')
            for version, refused in (('0.43.0+c53c70b', True),
                                     ('0.44.0+17ec64d', False),
                                     ('1.0.0', False)):
                with open(fake, 'w') as handle:
                    handle.write('#!/bin/sh\necho epubsana %s\n' % version)
                os.chmod(fake, 0o755)
                self.assertEqual(bool(install.version_failure(fake)), refused,
                                 version)
        finally:
            shutil.rmtree(folder, ignore_errors=True)


class RoundTests(LibraryTest):

    def test_the_next_round_plans_the_repaired_file(self):
        run = FakeRun([envelope_doc([fix_item(1)]),
                       envelope_doc([fix_item(1, 'fix.empty_title',
                                              'confirm_needed')])])
        session = self.lib.session(run)
        try:
            self.assertEqual(repair.plan_step(session)['plan'].fixes[0].index, 1)
            result = repair.apply_step(session, [1])
            self.assertEqual(result['plan'].fixes[0].fix_id, 'fix.empty_title')
            planned = [c[1] for c in run.calls if c[0] == 'plan']
            self.assertEqual(planned[1], session.result_path)
            self.assertNotEqual(planned[0], planned[1])
            self.assertEqual(session.round, 2)
        finally:
            session.cleanup()

    def test_the_library_file_is_never_handed_to_epubsana(self):
        run = FakeRun([envelope_doc([fix_item(1)]), envelope_doc()])
        session = self.lib.session(run)
        try:
            repair.plan_step(session)
            repair.apply_step(session, [1])
            library = self.lib.db.format_abspath(self.lib.book_id, 'EPUB')
            for call in run.calls:
                self.assertNotEqual(os.path.realpath(call[1]),
                                    os.path.realpath(library))
        finally:
            session.cleanup()

    def test_rounds_stop_at_the_limit(self):
        plans = [envelope_doc([fix_item(1)])] * (repair.MAX_ROUNDS + 2)
        session = self.lib.session(FakeRun(plans))
        try:
            repair.plan_step(session)
            for _ in range(repair.MAX_ROUNDS):
                result = repair.apply_step(session, [1])
            self.assertIsNone(result['plan'])
            self.assertFalse(session.more_rounds)
        finally:
            session.cleanup()

    def test_all_reverted_leaves_nothing_to_write(self):
        session = self.lib.session(FakeRun([envelope_doc([fix_item(1)])],
                                           revert=True))
        try:
            repair.plan_step(session)
            result = repair.apply_step(session, [1])
            self.assertIsNone(result['plan'])
            self.assertIsNone(session.result_path)
            with self.assertRaises(repair.RepairError):
                repair.write_back(self.lib.db, session)
            self.assertEqual(self.lib.epub(), read(self.lib.first))
        finally:
            session.cleanup()

    def test_a_failure_is_a_sentence_not_a_traceback(self):
        class Refusing(FakeRun):
            def plan(self, binary, epub_path):
                raise EnvelopeError('error: something epubsana says')
        session = self.lib.session(Refusing([]))
        try:
            self.assertIn('something epubsana says',
                          repair.plan_step(session)['error'])
        finally:
            session.cleanup()

    def test_temporary_files_go(self):
        session = self.lib.session(FakeRun([envelope_doc([fix_item(1)])]))
        session.plan()
        session.apply([1])
        tmp = session.tmp
        session.cleanup()
        self.assertFalse(os.path.exists(tmp))


class WriteBackTests(LibraryTest):

    def test_the_first_repair_keeps_the_book_as_original_epub(self):
        written = self.lib.repaired_once()
        self.assertEqual(written.kept, repair.ORIGINAL)
        self.assertEqual(self.lib.epub('ORIGINAL_EPUB'), read(self.lib.first))
        self.assertEqual(self.lib.epub(), read(self.lib.first) + b'+')
        record = repair.read_record(self.lib.db, self.lib.book_id)
        self.assertEqual(record['kept']['where'], repair.ORIGINAL)
        self.assertEqual(len(record['repairs']), 1)
        self.assertEqual(record['repairs'][0]['applied'][0]['fix_id'],
                         'fix.html_entities')
        self.assertEqual(record['repairs'][0]['epubsana'], '0.44.0+17ec64d')

    def test_an_original_epub_already_there_is_left_alone(self):
        """JSWolf, 376411 #3: never touch an existing ORIGINAL_EPUB."""
        other = build_epub(os.path.join(self.lib.files, 'polished.epub'),
                           marker='polished')
        self.lib.db.add_format(self.lib.book_id, 'ORIGINAL_EPUB', other,
                               run_hooks=False)
        written = self.lib.repaired_once()
        self.assertEqual(written.kept, repair.BACKUP)
        self.assertEqual(self.lib.epub('ORIGINAL_EPUB'), read(other))
        self.assertIn(repair.BACKUP, self.lib.extra())
        copy = io.BytesIO()
        self.lib.db.copy_extra_file_to(self.lib.book_id, repair.BACKUP, copy)
        self.assertEqual(copy.getvalue(), read(self.lib.first))

    def test_a_second_repair_keeps_the_first_copy(self):
        self.lib.repaired_once()
        written = self.lib.repaired_once()
        self.assertIsNone(written.kept)
        self.assertEqual(written.kept_earlier, repair.ORIGINAL)
        self.assertEqual(self.lib.epub('ORIGINAL_EPUB'), read(self.lib.first))
        self.assertNotIn(repair.BACKUP, self.lib.extra())
        self.assertEqual(len(repair.read_record(
            self.lib.db, self.lib.book_id)['repairs']), 2)

    def test_after_calibres_own_restore_the_next_repair_keeps_again(self):
        self.lib.repaired_once()
        self.lib.db.restore_original_format(self.lib.book_id, 'ORIGINAL_EPUB')
        written = self.lib.repaired_once()
        self.assertEqual(written.kept, repair.ORIGINAL)
        self.assertEqual(self.lib.epub('ORIGINAL_EPUB'), read(self.lib.first))

    def test_a_book_changed_meanwhile_is_not_written(self):
        session = self.lib.session(FakeRun([envelope_doc([fix_item(1)])]))
        try:
            session.plan()
            session.apply([1])
            edited = build_epub(os.path.join(self.lib.files, 'edited.epub'),
                                marker='edited')
            self.lib.db.add_format(self.lib.book_id, 'EPUB', edited,
                               run_hooks=False)
            with self.assertRaises(repair.RepairError):
                repair.write_back(self.lib.db, session)
            self.assertEqual(self.lib.epub(), read(edited))
            self.assertIsNone(self.lib.epub('ORIGINAL_EPUB'))
            self.assertEqual(self.lib.extra(), set())
        finally:
            session.cleanup()

    def test_a_kepub_made_before_is_mentioned(self):
        self.lib.db.add_format(self.lib.book_id, 'KEPUB', self.lib.first,
                               run_hooks=False)
        written = self.lib.repaired_once()
        self.assertTrue(written.has_kepub)


class UndoTests(LibraryTest):

    def test_nothing_to_undo_before_a_repair(self):
        self.assertIsNone(repair.check_undo(self.lib.db,
                                            self.lib.book_id).where)

    def test_undo_through_original_epub(self):
        self.lib.repaired_once()
        self.assertFalse(repair.check_undo(self.lib.db,
                                           self.lib.book_id).edited_since)
        self.assertEqual(repair.undo(self.lib.db, self.lib.book_id),
                         repair.ORIGINAL)
        self.assertEqual(self.lib.epub(), read(self.lib.first))
        self.assertIsNone(self.lib.epub('ORIGINAL_EPUB'))
        record = repair.read_record(self.lib.db, self.lib.book_id)
        self.assertIsNone(record['kept'])
        self.assertTrue(record['repairs'][-1]['undone'])

    def test_undo_through_the_data_file_leaves_the_other_original(self):
        other = build_epub(os.path.join(self.lib.files, 'polished.epub'),
                           marker='polished')
        self.lib.db.add_format(self.lib.book_id, 'ORIGINAL_EPUB', other,
                               run_hooks=False)
        self.lib.repaired_once()
        self.assertEqual(repair.undo(self.lib.db, self.lib.book_id),
                         repair.BACKUP)
        self.assertEqual(self.lib.epub(), read(self.lib.first))
        self.assertEqual(self.lib.epub('ORIGINAL_EPUB'), read(other))
        self.assertNotIn(repair.BACKUP, self.lib.extra())

    def test_an_edit_after_the_repair_is_noticed(self):
        self.lib.repaired_once()
        edited = build_epub(os.path.join(self.lib.files, 'edited.epub'),
                            marker='edited')
        self.lib.db.add_format(self.lib.book_id, 'EPUB', edited,
                               run_hooks=False)
        self.assertTrue(repair.check_undo(self.lib.db,
                                          self.lib.book_id).edited_since)

    def test_a_changed_original_is_not_used(self):
        self.lib.repaired_once()
        other = build_epub(os.path.join(self.lib.files, 'other.epub'),
                           marker='other')
        self.lib.db.add_format(self.lib.book_id, 'ORIGINAL_EPUB', other,
                               run_hooks=False)
        check = repair.check_undo(self.lib.db, self.lib.book_id)
        self.assertIsNone(check.where)
        self.assertIn('no longer there, or has changed', check.reason)
        with self.assertRaises(repair.RepairError):
            repair.undo(self.lib.db, self.lib.book_id)
        self.assertEqual(self.lib.epub('ORIGINAL_EPUB'), read(other))


class ReportTests(LibraryTest):

    def test_it_says_what_was_done_and_where_the_book_is_kept(self):
        self.lib.db.add_format(self.lib.book_id, 'KEPUB', self.lib.first,
                               run_hooks=False)
        run = FakeRun([envelope_doc([fix_item(1)])])
        session = self.lib.session(run)
        try:
            session.plan()
            session.apply([1])
            written = repair.write_back(self.lib.db, session)
            summary, details = repair.report(session, written)
        finally:
            session.cleanup()
        self.assertIn('1 repair made', summary)
        self.assertIn('before: 2 fatal; after: 1 error', summary)
        self.assertIn('ORIGINAL_EPUB', summary)
        self.assertIn('KEPUB', summary)
        self.assertIn('plugin %s, epubsana 0.44.0+17ec64d' % _sub.PLUGIN_VERSION,
                      details)
        self.assertIn('Fix 1 (fix.html_entities)', details)


class RealRepairerTests(LibraryTest):

    def setUp(self):
        self.binary = real_binary()
        if self.binary is None:
            self.skipTest('no epubsana binary: set EPUBSANA_BINARY')
        LibraryTest.setUp(self)

    def test_two_rounds_then_valid(self):
        """The layered book of 2026-11-28: the entity, then the title."""
        session = self.lib.session(runner)
        session.binary = self.binary
        try:
            first = repair.plan_step(session)['plan']
            self.assertEqual([f.fix_id for f in first.outcome('proposed')],
                             ['fix.html_entities'])
            self.assertTrue(first.fixes[0].rationale)
            second = repair.apply_step(session, [1])['plan']
            self.assertEqual([f.fix_id for f in second.outcome('proposed')],
                             ['fix.empty_title'])
            self.assertEqual(second.fixes[0].tier, 'confirm_needed')
            third = repair.apply_step(session, [second.fixes[0].index])
            self.assertEqual(third['applied'].counts('after'),
                             dict.fromkeys(('fatals', 'errors', 'warnings',
                                            'infos', 'usages'), 0))
            self.assertIsNotNone(third['plan'])
            self.assertEqual(third['plan'].outcome('proposed'), [])
            written = repair.write_back(self.lib.db, session)
        finally:
            session.cleanup()
        self.assertEqual(written.kept, repair.ORIGINAL)
        self.assertEqual(self.lib.epub('ORIGINAL_EPUB'), read(self.lib.first))
        recheck = runner.plan(self.binary,
                              self.lib.db.format_abspath(self.lib.book_id,
                                                         'EPUB'))
        self.assertEqual(recheck.count('errors_before')
                         + recheck.count('fatals_before'), 0)

    def test_an_unreadable_book_is_a_sentence(self):
        bad = os.path.join(self.lib.files, 'bad.epub')
        with open(bad, 'wb') as handle:
            handle.write(b'not an epub')
        self.lib.db.add_format(self.lib.book_id, 'EPUB', bad,
                               run_hooks=False)
        session = self.lib.session(runner)
        session.binary = self.binary
        try:
            self.assertIn('cannot read', repair.plan_step(session)['error'])
        finally:
            session.cleanup()

    def test_the_binary_is_new_enough(self):
        self.assertIsNone(install.version_failure(self.binary))


_app = None


def qt_app():
    """One QApplication for the run, under Fusion: `CalibreStyle` wants more
    of a running calibre than a test has."""
    global _app
    if _app is None:
        from calibre.gui2 import Application
        _app = Application([])
        _app.setStyle('Fusion')
    return _app


class DialogTests(LibraryTest):

    def plan(self):
        return parse_envelope(json.dumps(envelope_doc([
            fix_item(1, message='Map <entities>'),
            fix_item(2, 'fix.empty_title', 'confirm_needed',
                     rationale='Check the quoted words.')])))

    def test_safe_fixes_are_ticked_and_the_others_are_not(self):
        qt_app()
        from calibre_plugins.epubsana.dialog import PlanDialog
        session = self.lib.session(FakeRun([]))
        try:
            dialog = PlanDialog(None, session, self.plan())
            self.assertEqual(dialog.ticked(), [1])
            self.assertTrue(dialog.apply_button.isEnabled())
            from qt.core import Qt
            dialog.items[0][0].setCheckState(0, Qt.CheckState.Unchecked)
            self.assertEqual(dialog.ticked(), [])
            self.assertFalse(dialog.apply_button.isEnabled())
            dialog.items[1][0].setCheckState(0, Qt.CheckState.Checked)
            dialog._apply()
            self.assertEqual(dialog.choice, ('apply', [2]))
        finally:
            session.cleanup()

    def test_the_first_window_links_an_update_and_later_ones_do_not(self):
        qt_app()
        from calibre_plugins.epubsana.dialog import PlanDialog
        session = self.lib.session(FakeRun([]))
        try:
            session.install_note = 'updated epubsana 0.52.0 to 0.53.0'
            session.plans.append(self.plan())
            dialog = PlanDialog(None, session, self.plan())
            self.assertTrue(dialog.note.openExternalLinks())
            self.assertIn('/epubsana/releases', dialog.note.text())
            session.plans.append(self.plan())
            later = PlanDialog(None, session, self.plan())
            self.assertFalse(hasattr(later, 'note'))
        finally:
            session.cleanup()

    def many(self):
        # Interleaved, as a plan may list them: the groups keep plan order.
        items = []
        for i in range(1, 101):
            if i % 2:
                items.append(fix_item(i))
            else:
                items.append(fix_item(i, 'fix.empty_title', 'confirm_needed'))
        return parse_envelope(json.dumps(envelope_doc(items)))

    def test_one_tick_box_per_kind_ticks_all_of_it(self):
        qt_app()
        from qt.core import Qt
        from calibre_plugins.epubsana.dialog import PlanDialog
        session = self.lib.session(FakeRun([]))
        try:
            dialog = PlanDialog(None, session, self.many())
            self.assertEqual(dialog.tree.topLevelItemCount(), 2)
            safe, check = (dialog.tree.topLevelItem(0),
                           dialog.tree.topLevelItem(1))
            self.assertEqual(safe.text(0), 'Safe (50)')
            self.assertEqual(check.text(0), 'Check first (50)')
            self.assertEqual(safe.childCount(), 50)
            self.assertEqual(safe.checkState(0), Qt.CheckState.Checked)
            self.assertEqual(check.checkState(0), Qt.CheckState.Unchecked)
            odd = list(range(1, 101, 2))
            self.assertEqual(dialog.ticked(), odd)

            check.setCheckState(0, Qt.CheckState.Checked)
            self.assertEqual(dialog.ticked(), list(range(1, 101)))
            safe.setCheckState(0, Qt.CheckState.Unchecked)
            self.assertEqual(dialog.ticked(), list(range(2, 101, 2)))

            # One line cleared: the kind shows a partial tick.
            check.child(0).setCheckState(0, Qt.CheckState.Unchecked)
            self.assertEqual(check.checkState(0),
                             Qt.CheckState.PartiallyChecked)
            self.assertEqual(dialog.ticked(), list(range(4, 101, 2)))

            check.setCheckState(0, Qt.CheckState.Unchecked)
            self.assertEqual(dialog.ticked(), [])
            self.assertFalse(dialog.apply_button.isEnabled())
        finally:
            session.cleanup()

    def test_a_kind_line_explains_itself(self):
        qt_app()
        from calibre_plugins.epubsana.dialog import PlanDialog
        session = self.lib.session(FakeRun([]))
        try:
            dialog = PlanDialog(None, session, self.many())
            self.assertIs(dialog.tree.currentItem(), dialog.items[0][0])
            dialog.tree.setCurrentItem(dialog.tree.topLevelItem(1))
            text = dialog.detail.toPlainText()
            self.assertIn('Check first: 50 repairs', text)
            self.assertIn('ticks every repair under it', text)
            self.assertIn('your judgement', text)
        finally:
            session.cleanup()

    def test_only_the_kinds_in_the_plan_get_a_line(self):
        qt_app()
        from calibre_plugins.epubsana.dialog import PlanDialog
        session = self.lib.session(FakeRun([]))
        try:
            plan = parse_envelope(json.dumps(envelope_doc([
                fix_item(3, 'fix.empty_title', 'confirm_needed')])))
            dialog = PlanDialog(None, session, plan)
            self.assertEqual(dialog.tree.topLevelItemCount(), 1)
            self.assertEqual(dialog.tree.topLevelItem(0).text(0),
                             'Check first (1)')
            self.assertEqual(dialog.ticked(), [])
        finally:
            session.cleanup()

    def test_the_detail_shows_the_rationale_and_the_changes_escaped(self):
        from calibre_plugins.epubsana.dialog import detail_html
        fixes = self.plan().fixes
        html = detail_html(fixes[0])
        self.assertIn('Map &lt;entities&gt;', html)
        self.assertIn('Safe because.', html)
        self.assertIn('replace &amp;nbsp; -&gt; x', html)
        self.assertIn('read what changes', detail_html(fixes[1]))


class ConfigTests(unittest.TestCase):

    def test_it_saves_what_it_shows(self):
        qt_app()
        saved = cfg.prefs['autoupdate']
        try:
            cfg.prefs['autoupdate'] = True
            widget = cfg.ConfigWidget()
            self.assertTrue(widget.autoupdate.isChecked())
            widget.autoupdate.setChecked(False)
            widget.save_settings()
            self.assertFalse(cfg.prefs['autoupdate'])
        finally:
            cfg.prefs['autoupdate'] = saved


class ActionTests(unittest.TestCase):

    def test_it_imports(self):
        qt_app()
        import calibre_plugins.epubsana.action as action
        self.assertEqual(action.EpubsanaAction.name, 'epubsana')

    def test_every_menu_entry_reaches_its_method(self):
        """Read from the source: `genesis` needs a running calibre."""
        import ast
        import calibre_plugins.epubsana.action as action
        path = os.path.join(PLUGIN_DIR, 'action.py')
        with open(path, encoding='utf-8') as handle:
            tree = ast.parse(handle.read(), path)
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef)
                   and n.name == 'EpubsanaAction')
        genesis = next(n for n in cls.body if isinstance(n, ast.FunctionDef)
                       and n.name == 'genesis')
        source = ast.unparse(genesis)
        for unique, method in action.MENU:
            self.assertIn("'%s'" % unique, source)
            self.assertIn('triggered=self.%s' % method, source)

    def test_the_icon_is_asked_for_by_the_plugins_name(self):
        import ast
        path = os.path.join(PLUGIN_DIR, 'action.py')
        with open(path, encoding='utf-8') as handle:
            tree = ast.parse(handle.read(), path)
        calls = [n for n in ast.walk(tree)
                 if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                 and n.func.id == 'get' and n.args
                 and isinstance(n.args[0], ast.Constant)
                 and n.args[0].value == 'plugin.png']
        self.assertEqual(len(calls), 1)
        self.assertEqual([getattr(a, 'id', None) for a in calls[0].args[1:]],
                         ['PLUGIN_NAME'])


class BuildTests(unittest.TestCase):

    def test_the_zip_is_what_calibre_installs(self):
        # Loaded by path under its own name: calibre's interpreter already has
        # a module called `build`.
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            'epubsana_build', os.path.join(PLUGIN_DIR, 'build.py'))
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        path = build.build()
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
        self.assertIn('epubsana_calibre_v%s.zip' % _sub.PLUGIN_VERSION,
                      os.path.basename(path))
        for required in ('__init__.py', 'plugin-import-name-epubsana.txt',
                         'plugin.png', 'LICENSE', 'action.py', 'repair.py',
                         'dialog.py', 'client/binary.py'):
            self.assertIn(required, names)
        for name in names:
            self.assertFalse(name.startswith(('tests/', 'build.py', 'forum.py',
                                              'make_icon.py')), name)
            self.assertNotIn('__pycache__', name)
            self.assertNotIn(os.path.basename(name),
                             ('epubsana', 'epubsana.exe', 'README.md',
                              'CHANGELOG.md'))


class SourceTests(unittest.TestCase):

    def test_every_source_file_is_gpl_3_only(self):
        for dirpath, _dirs, files in os.walk(PLUGIN_DIR):
            if '__pycache__' in dirpath:
                continue
            for name in files:
                if not name.endswith('.py'):
                    continue
                path = os.path.join(dirpath, name)
                with open(path, encoding='utf-8') as handle:
                    head = handle.read(600)
                self.assertIn('SPDX-License-Identifier: GPL-3.0-only', head, path)
                self.assertNotIn('any later version', head, path)

    def test_the_shipped_icon_is_the_one_make_icon_draws(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            'epubsana_make_icon', os.path.join(PLUGIN_DIR, 'make_icon.py'))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with open(os.path.join(PLUGIN_DIR, 'plugin.png'), 'rb') as handle:
            self.assertEqual(handle.read(), module.png(module.pixels()))


def run():
    """Build the suite from this module's namespace: `unittest.main()`
    collects nothing under `calibre-debug` and reports that as success."""
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    for obj in list(globals().values()):
        if isinstance(obj, type) and issubclass(obj, unittest.TestCase):
            suite.addTests(loader.loadTestsFromTestCase(obj))
    if not suite.countTestCases():
        raise SystemExit('no tests were collected; the suite is not running')
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if _LIBRARY_OPENED[0]:
        # calibre 9's background page counter outlives the test's library.
        time.sleep(15)
    raise SystemExit(0 if result.wasSuccessful() else 1)


if __name__ == '__main__':
    run()
