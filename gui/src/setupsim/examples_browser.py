########################################################################
#
# Copyright 2025 Volker Muehlhaus and IHP PDK Authors
#
# Licensed under the GNU General Public License, Version 3.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#    https://www.gnu.org/licenses/gpl-3.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
########################################################################
"""File > Examples: the examples in a table by solver, with a search, a picture and a description (example_files.py)."""

import html
import os

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QPixmap, QTextDocument
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton,
    QSplitter, QTextBrowser, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

if __package__ in (None, ""):
    import example_files
else:
    from . import example_files

COLUMNS = ("Example", "Frequency", "Ports", "Model size")


class ExamplesBrowser(QDialog):
    """Choose an example and where its copy goes. After accept(), model is the file to open."""

    def __init__(self, parent=None, folder="", examples=None):
        super().__init__(parent)
        self.setWindowTitle("Examples")
        self.resize(1000, 640)
        self.model = None
        self.readme = ""        # the README to show with the opened example
        self.examples = example_files.load_examples() if examples is None else examples

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search, for example: inductor    or: capacitor small")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self.show_matches)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(COLUMNS)
        self.tree.setRootIsDecorated(False)
        self.tree.setIndentation(12)
        self.tree.setAlternatingRowColors(True)
        self.tree.currentItemChanged.connect(lambda *_: self.show_example())
        self.tree.itemDoubleClicked.connect(lambda item, _column: self.open_example() if self.example() else None)
        self.items = {}
        for example in self.examples:
            group = next((item for item in self._groups() if item.text(0) == example.group), None)
            if group is None:
                group = QTreeWidgetItem(self.tree, [example.group])
                group.setFlags(Qt.ItemIsEnabled)
                group.setFirstColumnSpanned(True)
                font = group.font(0)
                font.setBold(True)
                group.setFont(0, font)
                group.setExpanded(True)
            item = QTreeWidgetItem(group, [example.title, example.frequency, str(example.ports or ""), example.size])
            item.setData(0, Qt.UserRole, example)
            item.setToolTip(3, f"{example.size}: {example_files.SIZES[example.size]}")
            self.items[example.name] = item
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for column in range(1, len(COLUMNS)):
            header.setSectionResizeMode(column, QHeaderView.ResizeToContents)
        self.nothing_label = QLabel("No example has all these words.")
        self.nothing_label.setVisible(False)

        self.picture_label = QLabel()
        self.picture_label.setAlignment(Qt.AlignCenter)
        self.picture_label.setMinimumSize(320, 220)
        self.text_label = QLabel()
        self.text_label.setWordWrap(True)
        self.text_label.setTextFormat(Qt.RichText)
        self.text_label.setAlignment(Qt.AlignTop)
        self.text_label.setOpenExternalLinks(True)
        self.text_label.setTextInteractionFlags(Qt.TextBrowserInteraction)

        self.folder_edit = QLineEdit(folder)
        self.folder_edit.setToolTip("The example is copied into a new folder in here, and the copy is opened.\n"
                                    "So the example itself always stays as it is.")
        self.folder_edit.textChanged.connect(lambda: self._update_button())
        browse_button = QPushButton("Browse...")
        browse_button.setAutoDefault(False)
        browse_button.clicked.connect(self.choose_folder)
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.open_button = buttons.addButton("Copy and Open", QDialogButtonBox.AcceptRole)
        self.open_button.setDefault(True)
        self.open_button.clicked.connect(self.open_example)
        buttons.rejected.connect(self.reject)

        sizes = ",  ".join(f"{size}: {meaning}" for size, meaning in example_files.SIZES.items())
        left, right = QWidget(), QWidget()
        left_layout, right_layout = QVBoxLayout(left), QVBoxLayout(right)
        for layout in (left_layout, right_layout):
            layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(self.search_edit)
        left_layout.addWidget(self.tree)
        left_layout.addWidget(self.nothing_label)
        size_label = QLabel(f"Model size, estimated for a notebook with 4 cores:\n{sizes}")
        size_label.setToolTip("Time and memory of the solver, without the time for the mesh. The worse one decides.\n"
                              "On Windows, Palace runs in WSL. WSL gets half of the memory of the computer, unless you\n"
                              "set it to more: 8 GB on a notebook with 16 GB.")
        left_layout.addWidget(size_label)
        right_layout.addWidget(self.picture_label)
        right_layout.addWidget(self.text_label, 1)
        splitter = QSplitter()
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setSizes([580, 420])
        splitter.setChildrenCollapsible(False)
        bottom = QHBoxLayout()
        bottom.addWidget(QLabel("Copy to folder:"))
        bottom.addWidget(self.folder_edit, 1)
        bottom.addWidget(browse_button)
        main_layout = QVBoxLayout(self)
        main_layout.addWidget(splitter, 1)
        main_layout.addLayout(bottom)
        main_layout.addWidget(buttons)

        if self.examples:
            self.tree.setCurrentItem(self.items[self.examples[0].name])
        self._update_button()
        self.search_edit.setFocus()

    def _groups(self):
        return [self.tree.topLevelItem(index) for index in range(self.tree.topLevelItemCount())]

    def example(self):
        """The chosen example, None if none is chosen"""
        item = self.tree.currentItem()
        return item.data(0, Qt.UserRole) if item is not None and not item.isHidden() else None

    def show_matches(self, words):
        """Only the examples that have all words of the search"""
        first = None
        for example in self.examples:
            found = example_files.matches(example, words)
            self.items[example.name].setHidden(not found)
            first = first or (self.items[example.name] if found else None)
        for group in self._groups():
            group.setHidden(all(group.child(index).isHidden() for index in range(group.childCount())))
        self.nothing_label.setVisible(first is None)
        if self.example() is None:
            self.tree.setCurrentItem(first)
        self.show_example()

    def show_example(self):
        example = self.example()
        self._update_button()
        if example is None:
            self.picture_label.clear()
            self.text_label.clear()
            return
        picture = QPixmap(example.picture)
        if not picture.isNull():
            picture = picture.scaled(400, 260, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.picture_label.setPixmap(picture)
        lines = [f"<h3>{html.escape(example.title)}</h3>", f"<p>{html.escape(example.text)}</p>",
                 f"<p><b>Model size:</b> {example.size} ({html.escape(example.run)})</p>",
                 f"<p><b>Keywords:</b> {html.escape(', '.join(example.keywords))}</p>"]
        if example.model.endswith(".py"):
            lines.insert(2, "<p>It opens as a script that is edited in place, because the tabs can't show all that it "
                            "does.</p>")
        if example.readme:
            lines.insert(2, "<p>Its README opens with it, in a window of its own, and is in the folder of the copy.</p>")
        if example.link:
            lines.append(f'<p><a href="{html.escape(example.link)}">More about it on GitHub</a></p>')
        self.text_label.setText("".join(lines))

    def _update_button(self):
        self.open_button.setEnabled(self.example() is not None and bool(self.folder_edit.text().strip()))

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Folder for the copies of the examples",
                                                  self.folder_edit.text())
        if folder:
            self.folder_edit.setText(folder)

    COPY_NOTES = {
        "older": "This copy is from an older version of the example. Make a new copy to get the current one.",
        "differs": "This copy is not the same as the example in this version of setupSim: it is from an older "
                   "version of the example, or was changed since. Make a new copy to get the current one.",
    }

    def _ask_about_copy(self, place, state="current"):
        """There is an earlier copy: "open" it, make a "new" one, or None to do nothing. A copy that is not the
        current example says so, with "new" as the default"""
        text = f"There is already a copy of this example:\n{place}"
        if state in self.COPY_NOTES:
            text += "\n\n" + self.COPY_NOTES[state]
        box = QMessageBox(QMessageBox.Question, "Examples", text, QMessageBox.Cancel, self)
        open_button = box.addButton("Open That Copy", QMessageBox.AcceptRole)
        new_button = box.addButton("Make a New Copy", QMessageBox.ActionRole)
        box.setDefaultButton(new_button if state in self.COPY_NOTES else open_button)
        box.exec()
        return {open_button: "open", new_button: "new"}.get(box.clickedButton())

    def open_example(self):
        example, folder = self.example(), self.folder_edit.text().strip()
        if example is None or not folder:
            return
        place = example_files.place_for(example, folder)
        earlier = example_files.copied_model(example, place)
        answer = self._ask_about_copy(place, example_files.state_of_copy(example, place)) if earlier else "new"
        if answer is None:
            return
        if answer == "open":
            self.model = earlier
        else:
            try:
                self.model = example_files.copy_example(example, example_files.free_place_for(example, folder))
            except OSError as error:
                QMessageBox.warning(self, "Examples", f"The example can't be copied to {folder}:\n{error.strerror}")
                return
        self.readme = example_files.readme_of_copy(example, self.model)
        self.accept()


class ReadmeWindow(QDialog):
    """The README of an example, with its pictures, next to the window: not modal, so the model can be looked at
    while reading it. Links to web pages open in the browser."""

    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.path = path
        self.setWindowTitle(f"{os.path.basename(os.path.dirname(path))} - README")
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.text = QTextBrowser()
        self.text.setOpenExternalLinks(True)
        self.text.setSource(QUrl.fromLocalFile(path), QTextDocument.MarkdownResource)     # pictures next to it
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.close)
        layout = QVBoxLayout(self)
        layout.addWidget(self.text)
        layout.addWidget(buttons)
        self.resize(820, 760)


def default_folder():
    """Where the copies go when nobody has chosen a folder yet"""
    return os.path.join(os.path.expanduser("~"), "setupSim_examples")
