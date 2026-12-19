# epubsana for calibre — the library-view action
# Copyright (C) 2026 Baris Kayadelen
# SPDX-License-Identifier: GPL-3.0-only
# See the LICENSE file at the root of this repository.
"""The toolbar button, the rounds of a repair, and putting a book back.

Built on what kepubverto for calibre and epubveri-plugins' library plugin
learned in calibre 9:

  * **epubsana runs as a `ThreadedJob`**, so it gets a line in the Jobs
    panel and calibre stays usable while a large book is validated.
  * **`ThreadedJob` calls its callback on the worker thread**, so the callback
    is wrapped in `Dispatcher`, constructed on the GUI thread. A callback that
    builds a dialog off the GUI thread takes calibre down.
  * **The binary is resolved on the GUI side before the first job**, so the
    plan and the apply runs of one repair use the same executable.

**One book, one repair at a time** (thread 376411, post #1). The library is
written once, on the GUI thread, after the last round (`repair.write_back`).
"""

from qt.core import QMenu, QToolButton

from calibre.gui2 import (Dispatcher, error_dialog, info_dialog,
                          question_dialog)
from calibre.gui2.actions import InterfaceAction
from calibre.gui2.threaded_jobs import ThreadedJob

from calibre_plugins.epubsana import PLUGIN_NAME
from calibre_plugins.epubsana import config as cfg
from calibre_plugins.epubsana import install
from calibre_plugins.epubsana import repair

#: The Jobs panel's type for this plugin's runs.
JOB_TYPE = 'epubsana_repair'

TITLE = 'epubsana'


class EpubsanaAction(InterfaceAction):

    name = PLUGIN_NAME
    #: The caption is the plugin's name: that is what users look for. The
    #: verb is in the tooltip. The shortcut is an empty tuple, not None, so
    #: the action can be bound under Preferences / Shortcuts.
    action_spec = (PLUGIN_NAME, None, 'Repair the selected book with epubsana',
                   ())
    #: The selection is read from `library_view`, which still holds the
    #: library's selection while a device view is showing.
    dont_add_to = frozenset([
        'toolbar-device', 'menubar-device', 'context-menu-device',
        'searchbar',
    ])
    #: Both halves of the button open the menu, and the arrow stays, like
    #: every other menu button in calibre.
    popup_type = QToolButton.ToolButtonPopupMode.MenuButtonPopup
    action_type = 'current'

    def genesis(self):
        #: The repair in progress, from its first plan until it is written or
        #: discarded. One at a time.
        self.session = None

        self.menu = QMenu(self.gui)
        self.repair_action = self.create_menu_action(
            self.menu, 'epubsana_repair', 'Repair the selected book…',
            shortcut=None, triggered=self.start)
        self.undo_action = self.create_menu_action(
            self.menu, 'epubsana_undo',
            'Put back the EPUB from before the repair…', shortcut=None,
            triggered=self.put_back)
        self.menu.addSeparator()
        self.settings_action = self.create_menu_action(
            self.menu, 'epubsana_settings', 'Settings', shortcut=None,
            triggered=self.show_settings)
        # Greyed out rather than hidden when there is nothing to do.
        self.menu.aboutToShow.connect(self._sync_menu)
        self._sync_menu()

        self.qaction.setMenu(self.menu)
        self.qaction.triggered.connect(self.show_menu)
        # `get_icons` with our name, so a user can replace the icon with
        # `<config>/resources/images/epubsana/plugin.png`. Injected by
        # calibre's zip loader, so looked up rather than called blind.
        get = globals().get('get_icons')
        if get is not None:
            self.qaction.setIcon(get('plugin.png', PLUGIN_NAME))

    def show_menu(self):
        """Open the menu under the button, the way the arrow does."""
        from qt.core import QCursor, QToolBar
        try:
            for owner in self.qaction.associatedObjects():
                if not isinstance(owner, QToolBar):
                    continue
                button = owner.widgetForAction(self.qaction)
                if isinstance(button, QToolButton) and button.isVisible():
                    return button.showMenu()
        except Exception:                               # noqa: BLE001
            pass
        self.menu.exec(QCursor.pos())

    def _selected_ids(self):
        try:
            rows = self.gui.library_view.selectionModel().selectedRows()
            return list(map(self.gui.library_view.model().id, rows))
        except Exception:                               # noqa: BLE001
            return []

    def _sync_menu(self):
        ids = self._selected_ids()
        self.repair_action.setEnabled(self.session is None and len(ids) == 1)
        can_undo = False
        if self.session is None and len(ids) == 1:
            try:
                db = self.gui.current_db.new_api
                can_undo = (repair.has_data_files(db)
                            and bool(repair.read_record(db, ids[0])['repairs']))
            except Exception:                           # noqa: BLE001
                can_undo = False
        self.undo_action.setEnabled(can_undo)

    def show_settings(self):
        """The plugin's own settings page, one click from the toolbar."""
        from calibre.customize.ui import find_plugin
        plugin = find_plugin(PLUGIN_NAME)
        if plugin is None:                              # pragma: no cover
            return error_dialog(
                self.gui, TITLE,
                'The settings page could not be opened. Preferences / '
                'Plugins / epubsana / Customize reaches the same page.',
                show=True)
        plugin.do_user_config(self.gui)

    def _library_id(self):
        try:
            return self.gui.current_db.library_id
        except Exception:                               # noqa: BLE001
            return None

    # -- starting ------------------------------------------------------------

    def _one_book(self):
        ids = self._selected_ids()
        if len(ids) != 1:
            error_dialog(self.gui, TITLE,
                         'Select one book. epubsana repairs one book at a '
                         'time, so that you can see each repair before it is '
                         'made.', show=True)
            return None
        return ids[0]

    def start(self):
        if self.session is not None:
            return error_dialog(
                self.gui, TITLE, 'A repair of "%s" is still in progress.'
                % self.session.title, show=True)
        book_id = self._one_book()
        if book_id is None:
            return
        db = self.gui.current_db.new_api
        if not repair.has_data_files(db):
            return error_dialog(
                self.gui, TITLE,
                'This calibre cannot store files with a book (data files), '
                'and the plugin needs that to keep the book as it was. '
                'Update calibre to use it.', show=True)
        title = db.field_for('title', book_id) or '(unknown)'
        path = db.format_abspath(book_id, repair.FORMAT)
        if not path:
            return error_dialog(self.gui, TITLE,
                                '"%s" has no EPUB to repair.' % title,
                                show=True)

        try:
            binary, note = install.ensure_binary(
                autoupdate=cfg.as_bool(cfg.prefs.get('autoupdate')))
        except Exception as exc:                        # noqa: BLE001
            return error_dialog(self.gui, TITLE,
                                install.install_failure(exc), show=True)
        if binary is None:
            return error_dialog(self.gui, TITLE, note, show=True)
        if note:
            self.gui.status_bar.show_message('epubsana: %s' % note, 8000)

        try:
            self.session = repair.Session(binary, book_id, title, path,
                                          library_id=self._library_id())
        except Exception as exc:                        # noqa: BLE001
            return error_dialog(self.gui, TITLE,
                                'The book could not be read: %s' % exc,
                                show=True)
        self.session.install_note = note
        self._run('epubsana: planning "%s"' % title, repair.plan_step,
                  (self.session,), self.planned)

    def _run(self, description, func, args, callback):
        def worker(*args, **_kwargs):
            # calibre passes `abort`, `log` and `notifications`; one book's
            # run is short and is not stopped halfway.
            return func(*args)
        job = ThreadedJob(JOB_TYPE, description, func=worker, args=args,
                          kwargs={}, callback=Dispatcher(callback),
                          killable=False)
        self.gui.job_manager.run_threaded_job(job)
        self.gui.status_bar.show_message(description + '…', 5000)

    # -- the rounds ----------------------------------------------------------

    def _current(self, job):
        """The session this job belongs to, if it is still wanted."""
        session = self.session
        if session is None:
            return None
        if job.result is None:
            self._end()
            self.gui.job_exception(job, dialog_title='epubsana could not '
                                   'finish')
            return None
        if session.library_id != self._library_id():
            self._end()
            error_dialog(self.gui, TITLE,
                         'The library changed during the repair of "%s", so '
                         'nothing was written.' % session.title, show=True)
            return None
        if 'error' in job.result:
            return self._fail(job.result['error'])
        return session

    def planned(self, job):
        session = self._current(job)
        if session is None:
            return
        plan = job.result['plan']
        if not plan.outcome('proposed'):
            self._end()
            message = ('epubsana proposes no repair for "%s". Findings in '
                       'the book: %s.' % (session.title, repair.counts_text(
                           plan.counts('before'))))
            if session.install_note:
                # Rich text only with a note: an update links to what
                # changed. Without one the message stays plain, so a title
                # is never read as markup.
                from html import escape
                message = '%s<br><br>%s' % (
                    escape(message), install.note_html(session.install_note))
            return info_dialog(self.gui, TITLE, message, show=True)
        self._ask(session, plan)

    def applied(self, job):
        session = self._current(job)
        if session is None:
            return
        plan = job.result.get('plan')
        if plan is not None and plan.outcome('proposed'):
            return self._ask(session, plan)
        self._finish()

    def _ask(self, session, plan):
        from calibre_plugins.epubsana.dialog import APPLY, FINISH, PlanDialog
        dialog = PlanDialog(self.gui, session, plan)
        dialog.exec()
        what, indices = dialog.choice
        if what == APPLY:
            return self._run('epubsana: repairing "%s"' % session.title,
                             repair.apply_step, (session, indices),
                             self.applied)
        if what == FINISH:
            return self._finish()
        self._end()
        self.gui.status_bar.show_message(
            'epubsana: nothing was written to "%s"' % session.title, 5000)

    def _fail(self, error):
        """A round failed. Repairs from earlier rounds are offered, not lost."""
        session = self.session
        if session.result_path is not None and question_dialog(
                self.gui, TITLE,
                'epubsana could not finish the last step for "%s": %s\n\n'
                'Write the repairs made before it to the library?'
                % (session.title, error), default_yes=False):
            return self._finish()
        self._end()
        error_dialog(self.gui, TITLE,
                     'Nothing was written to "%s".' % session.title,
                     det_msg=error, show=True)

    def _finish(self):
        session = self.session
        if session.result_path is None:
            self._end()
            return info_dialog(
                self.gui, TITLE,
                'No repair stayed applied to "%s" (epubsana undoes a repair '
                'that makes the book worse), so nothing was written.'
                % session.title, show=True)
        db = self.gui.current_db.new_api
        try:
            written = repair.write_back(db, session)
        except Exception as exc:                        # noqa: BLE001
            self._end()
            return error_dialog(self.gui, TITLE, str(exc), show=True)
        summary, details = repair.report(session, written)
        self._end()
        self._refresh(session.book_id)
        info_dialog(self.gui, TITLE, summary, det_msg=details, show=True)

    def _end(self):
        session, self.session = self.session, None
        if session is not None:
            session.cleanup()

    def _refresh(self, book_id):
        try:
            from qt.core import QModelIndex
            view = self.gui.library_view
            view.model().refresh_ids([book_id])
            current = view.currentIndex()
            if current.isValid():
                view.model().current_changed(current, QModelIndex())
        except Exception:                               # noqa: BLE001
            pass

    # -- putting a book back -------------------------------------------------

    def put_back(self):
        book_id = self._one_book()
        if book_id is None:
            return
        db = self.gui.current_db.new_api
        title = db.field_for('title', book_id) or '(unknown)'
        check = repair.check_undo(db, book_id)
        if check.where is None:
            return error_dialog(self.gui, TITLE, 'Nothing to put back for '
                                '"%s": %s.' % (title, check.reason), show=True)
        question = ('Put back the EPUB of "%s" as it was before epubsana '
                    'repaired it?' % title)
        if check.edited_since:
            question += (' The EPUB has changed since the repair, and those '
                         'changes will be lost too.')
        if not question_dialog(self.gui, TITLE, question,
                               default_yes=not check.edited_since):
            return
        try:
            repair.undo(db, book_id)
        except Exception as exc:                        # noqa: BLE001
            return error_dialog(self.gui, TITLE, str(exc), show=True)
        self._refresh(book_id)
        self.gui.status_bar.show_message(
            'epubsana: "%s" is back as it was before the repair' % title, 8000)

    def library_changed(self, db):
        """A running repair notices it in its callback and writes nothing."""
        self._sync_menu()


# Kept for the tests: the menu's entries and the methods they call.
MENU = (('epubsana_repair', 'start'), ('epubsana_undo', 'put_back'),
        ('epubsana_settings', 'show_settings'))
