# epubsana for calibre — the plan window
# Copyright (C) 2026 Baris Kayadelen
# SPDX-License-Identifier: GPL-3.0-only
# See the LICENSE file at the root of this repository.
"""The window that asks which repairs to make.

One line per proposed fix, with a tick box, under a line for its kind
(*Safe*, *Check first*). The `auto_safe` fixes are ticked, the
`confirm_needed` ones are not, so a reader who only presses Enter gets the
safe ones. The kind's own tick box ticks or clears every fix under it and
shows a partial tick when some are ticked: a book with a hundred findings is
not ticked line by line, and ticking all of them is still a choice made with
the kind's name in front of you (Baris, 2026-11-28). Selecting a line shows what epubsana says about
the fix: the finding it repairs, why the repair is safe and what to check
(`data.rationale`), and every file it touches with what changes there. For
an encoding repair that is where the decoded text is quoted.

**Modal.** The library is not written until the last round, and while this
window is open nothing else can change the book or switch the library under
it. Between rounds, while epubsana works, the window is closed and the job
is in the Jobs panel.
"""

from qt.core import (QAbstractItemView, QDialog, QDialogButtonBox, QLabel,
                     QPushButton, QSplitter, QTextBrowser, QTreeWidget,
                     QTreeWidgetItem, QVBoxLayout, Qt)

from calibre_plugins.epubsana import install
from calibre_plugins.epubsana.repair import counts_text

APPLY, FINISH, DISCARD = 'apply', 'finish', 'discard'

TIER_LABELS = {'auto_safe': 'Safe', 'confirm_needed': 'Check first'}
#: The order of the kind lines. A tier epubsana adds later comes after these,
#: under its own name.
TIER_ORDER = ('auto_safe', 'confirm_needed')
COLUMNS = ('Repair', 'Kind', 'Finding')


def _escape(text):
    return (str(text or '').replace('&', '&amp;').replace('<', '&lt;')
            .replace('>', '&gt;'))


def detail_html(fix):
    """What the detail pane shows for one fix. Plain enough to test."""
    parts = ['<p><b>%s</b></p>' % _escape(fix.message)]
    finding = ' '.join(p for p in (fix.severity, fix.code, fix.rule) if p)
    if finding:
        parts.append('<p>Repairs: %s%s</p>' % (
            _escape(finding),
            ' in %s' % _escape(fix.location) if fix.location else ''))
    tier = TIER_LABELS.get(fix.tier, fix.tier)
    if fix.tier == 'confirm_needed':
        tier += ': read what changes before you tick it'
    parts.append('<p>%s</p>' % _escape(tier))
    if fix.rationale:
        parts.append('<p>%s</p>' % _escape(fix.rationale))
    if fix.changes:
        parts.append('<p>What changes:</p><ul>')
        for change in fix.changes:
            parts.append('<li><code>%s</code>: %s</li>'
                         % (_escape(change.path), _escape(change.note)))
        parts.append('</ul>')
    return ''.join(parts)


def group_html(tier, fixes):
    """What the detail pane shows for a kind's line."""
    count = len(fixes)
    parts = ['<p><b>%s: %d repair%s</b></p>' % (
        _escape(TIER_LABELS.get(tier, tier)), count,
        '' if count == 1 else 's')]
    parts.append('<p>Ticking this line ticks every repair under it; '
                 'clearing it clears them all.</p>')
    if tier == 'confirm_needed':
        parts.append('<p>These need your judgement: select each one to read '
                     'what it changes.</p>')
    return ''.join(parts)


def grouped(fixes):
    """`[(tier, [fix, ...]), ...]` in `TIER_ORDER`, fixes in plan order."""
    tiers = {}
    for fix in fixes:
        tiers.setdefault(fix.tier, []).append(fix)
    order = [t for t in TIER_ORDER if t in tiers]
    order += [t for t in tiers if t not in TIER_ORDER]
    return [(tier, tiers[tier]) for tier in order]


class PlanDialog(QDialog):
    """`exec()`, then `choice` is `(APPLY, indices)`, `(FINISH, None)` or
    `(DISCARD, None)`."""

    def __init__(self, parent, session, plan):
        QDialog.__init__(self, parent)
        self.session = session
        self.fixes = plan.outcome('proposed')
        self.choice = (DISCARD, None)
        later = session.round > 1
        self.setWindowTitle('epubsana: %s' % session.title)
        self.resize(860, 560)
        layout = QVBoxLayout(self)

        count = len(self.fixes)
        if later:
            intro = ('The repairs you approved are made. With them out of the '
                     'way, epubsana found %d more it can make (round %d):'
                     % (count, session.round))
        else:
            intro = ('epubsana proposes %d repair%s. The safe ones are '
                     'ticked; the ones that need your judgement are not. '
                     'Nothing is written to your library until you finish.'
                     % (count, '' if count == 1 else 's'))
        label = QLabel(intro, self)
        label.setWordWrap(True)
        layout.addWidget(label)
        findings = QLabel('Findings in the book now: %s'
                          % counts_text(plan.counts('before')), self)
        findings.setStyleSheet('color: palette(mid);')
        layout.addWidget(findings)
        if session.install_note and not later:
            #: An update links to what changed: the plugin fetches epubsana
            #: by itself, so this is where a user hears of a new release.
            self.note = QLabel(install.note_html(session.install_note), self)
            self.note.setTextFormat(Qt.TextFormat.RichText)
            self.note.setOpenExternalLinks(True)
            self.note.setWordWrap(True)
            layout.addWidget(self.note)

        splitter = QSplitter(Qt.Orientation.Vertical, self)
        self.tree = QTreeWidget(splitter)
        self.tree.setColumnCount(len(COLUMNS))
        self.tree.setHeaderLabels(COLUMNS)
        self.tree.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection)
        #: Each fix's line and each kind's line, for `ticked` and `_show`.
        self.items = []
        self.groups = []
        for tier, fixes in grouped(self.fixes):
            label = TIER_LABELS.get(tier, tier)
            group = QTreeWidgetItem(['%s (%d)' % (label, len(fixes)), label,
                                     ''])
            group.setFlags(group.flags() | Qt.ItemFlag.ItemIsUserCheckable
                           | Qt.ItemFlag.ItemIsAutoTristate)
            font = group.font(0)
            font.setBold(True)
            group.setFont(0, font)
            self.tree.addTopLevelItem(group)
            self.groups.append((group, tier, fixes))
            for fix in fixes:
                item = QTreeWidgetItem(group, [
                    fix.message, label,
                    ' '.join(p for p in (fix.severity, fix.code) if p)])
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(0, Qt.CheckState.Checked if fix.auto_safe
                                   else Qt.CheckState.Unchecked)
                item.setToolTip(0, fix.message)
                self.items.append((item, fix))
        self.tree.expandAll()
        self.tree.setColumnWidth(0, 560)
        self.tree.itemChanged.connect(self._sync)
        self.tree.currentItemChanged.connect(self._show)
        self.detail = QTextBrowser(splitter)
        self.detail.setOpenLinks(False)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter)

        buttons = QDialogButtonBox(self)
        self.apply_button = QPushButton('Make the ticked repairs', self)
        self.apply_button.setDefault(True)
        self.apply_button.clicked.connect(self._apply)
        buttons.addButton(self.apply_button,
                          QDialogButtonBox.ButtonRole.AcceptRole)
        if later:
            finish = QPushButton('Keep what is done', self)
            finish.setToolTip('Write the repairs already made to the library '
                              'and make none of these.')
            finish.clicked.connect(self._finish)
            buttons.addButton(finish, QDialogButtonBox.ButtonRole.ActionRole)
            discard = QPushButton('Discard everything', self)
            discard.setToolTip('Write nothing: the book stays as it is in the '
                               'library.')
        else:
            discard = QPushButton('Cancel', self)
            discard.setToolTip('Write nothing.')
        discard.clicked.connect(self.reject)
        buttons.addButton(discard, QDialogButtonBox.ButtonRole.RejectRole)
        layout.addWidget(buttons)

        if self.items:
            self.tree.setCurrentItem(self.items[0][0])
        self._sync()

    def ticked(self):
        """The ticked fixes' plan indices, in plan order."""
        ticked = set(id(fix) for item, fix in self.items
                     if item.checkState(0) == Qt.CheckState.Checked)
        return [fix.index for fix in self.fixes if id(fix) in ticked]

    def _sync(self, *_args):
        self.apply_button.setEnabled(bool(self.ticked()))

    def _show(self, current, _previous=None):
        if current is None:
            self.detail.clear()
            return
        for item, fix in self.items:
            if item is current:
                return self.detail.setHtml(detail_html(fix))
        for group, tier, fixes in self.groups:
            if group is current:
                return self.detail.setHtml(group_html(tier, fixes))
        self.detail.clear()

    def _apply(self):
        indices = self.ticked()
        if indices:
            self.choice = (APPLY, indices)
            self.accept()

    def _finish(self):
        self.choice = (FINISH, None)
        self.accept()
