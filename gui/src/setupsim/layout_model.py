########################################################################
#
# Copyright 2026 Volker Muehlhaus and IHP PDK Authors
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
"""What the layout file says about the model: ports, port walls, datatypes and stackup (gds_entries.py of gds2sim).

An export of the KLayout plug-in has all of this in its GDSII file, with a seal that says that it is complete. Which
source counts:

  a settings file is open             its ports count. A sealed layout that says something else: a bar offers the update
  a new model, with a sealed layout   everything comes from the layout
  port settings without the seal      nothing happens by itself: an older export, or a design layout. The button on
                                      the Ports tab takes them
  a model script edited in place      the script counts

Impedance and voltage in the layout are start values, so other ones are no difference. The .simcfg of the export has
the same content; where it already says that the layout has changed, the layout doesn't say it again.
"""

import os

import gdstk
from PySide6.QtWidgets import QMessageBox

from gds2sim.core.layout.gds_entries import WALL_SIDES, read_entries

if __package__ in (None, ""):
    import simulator_choice
    from config_update import own_stackup_path, port_differences, purposes_of, same_path
else:
    from . import simulator_choice
    from .config_update import own_stackup_path, port_differences, purposes_of, same_path


def differences(ports, values, entries):
    """What a sealed layout has and the model doesn't, as (readable differences, sides with a port wall only in the
    layout). ports, values: of the model, as in a settings file."""
    found = []
    if entries.ports:       # a layout without ports: they are set in the program
        # a port shape without settings in the layout can have got them in the program
        found = port_differences([port for port in ports if port.get("source_layernum") not in entries.left_out],
                                 entries.ports)
    found += [f"purpose {number}: not read by this model"
              for number in sorted(set(entries.purposes) - purposes_of(values))]
    walls = simulator_choice.port_wall_sides(values)
    return found, [side for side in entries.walls if side not in walls]


def _list(words):
    words = [str(word) for word in words]
    return " and ".join(filter(None, [", ".join(words[:-1]), words[-1] if words else ""]))


class LayoutModel:
    """One for each main window. The window tells when the layout was read or chosen, and when to look again."""

    def __init__(self, window):
        self.window = window
        self._file = None           # (path, time, size) of the file that the entries are from
        self._entries = {}          # {cell name, "" for the design cell: LayoutEntries}
        self._taken = None          # what a new model got from its layout: {"ports": ..., "stackup": ...}
        self._shown = None          # the differences that were shown last: they can be meant
        self._bar = None            # the text of the bar, if it is about the layout

    # ---------- the entries of the layout file ----------

    def _path(self):
        return self.window.saved_values.get("GdsFile") or ""

    @staticmethod
    def _stamp(path):
        try:
            state = os.stat(path)
        except OSError:
            return None
        return (os.path.abspath(path), state.st_mtime_ns, state.st_size)

    def layout_read(self, path, library):
        """The window has read a layout file: keep what it says, so that the file is not read again."""
        self._file, self._entries = self._stamp(path), {}
        self._entries[""] = read_entries(library)
        cell = self.window.saved_values.get("cellname") or ""
        if cell and cell != self._entries[""].cell and any(cell == other.name for other in library.cells):
            self._entries[cell] = read_entries(library, cell)

    def entries(self, look_again=False):
        """The LayoutEntries of the layout and cell of the model, None if there is no layout that can be read.
        look_again: read a file again that was changed since."""
        path, cell = self._path(), self.window.file_tab.chosen_cell()
        stamp = self._stamp(path)
        if stamp is None:
            return None
        known = self._entries if self._file is not None and self._file[0] == stamp[0] else {}
        if known and cell == known[""].cell:
            cell = ""
        if cell in known and (stamp == self._file or not look_again):
            return known[cell]
        try:
            library = gdstk.read_gds(path)
            if stamp != self._file:
                self._file, self._entries = stamp, {"": read_entries(library)}
            if cell not in self._entries:
                self._entries[cell] = read_entries(library, cell)
        except Exception:       # noqa: BLE001 - an unreadable layout: the window says so elsewhere
            return None
        return self._entries[cell]

    @staticmethod
    def _counts(entries):
        return entries is not None and entries.sealed and entries.kind == "em"

    # ---------- the model ----------

    def _is_em_model(self):
        return self.window.PHYSICS == "em"

    def _own_ports(self):
        return self.window.preserve_objects()

    def _is_new_model(self):
        """No settings file, no script, and no ports besides those of the layout that was chosen before"""
        window = self.window
        return (window.script_model is None and window.piece_set is None and window._current_config_file() is None
                and (not self._own_ports() or (self._taken is not None and self._own_ports() == self._taken["ports"])))

    def _export_settings(self):
        """(path, content) of the settings file that the export wrote next to the layout, None without one"""
        window, gds = self.window, self._path()
        path = os.path.splitext(gds)[0] + "." + window.CONFIG_SUFFIX
        data = window._read_config(path) if os.path.isfile(path) else None
        if data is None or data.get("application") != window.APP_NAME or not same_path(
                (data.get("saved_values") or {}).get("GdsFile"), gds, os.path.dirname(os.path.abspath(path))):
            return None
        return path, data

    def _say(self, text, *actions):
        self._bar = text
        self.window.show_info_bar(text, *actions)

    def _log(self, text):
        self.window.create_model_tab.log_area.appendPlainText(text + "\n")

    def _left_out(self, entries):
        """A sentence about port shapes that are not in the ports, "" without any"""
        metals = getattr(self.window, "metals_list", None)
        of_the_stackup = {int(number) for number in metals.getlayernumbers()} if metals is not None else set()
        layers = [layer for layer in entries.left_out if layer not in of_the_stackup]
        return f"Not in the list: the shapes on layer {_list(layers)}, without clear port settings." if layers else ""

    # ---------- a layout was chosen ----------

    def layout_chosen(self):
        """The designer has chosen a layout file. A new model gets everything that an export says in it."""
        window = self.window
        if self._bar is not None and window.info_bar_label.text() == self._bar:
            window.hide_info_bar()          # it was about the layout before
        self._bar = self._shown = None
        entries = self.entries()
        if entries is None or not self._is_em_model() or entries.too_new or not self._is_new_model():
            self.refresh_notice()
        elif self._counts(entries):
            self._take_all(entries)
        elif entries.ports:
            export = self._export_settings()
            if export is not None:
                name = os.path.basename(export[0])
                self._say(f"{name} is the settings file of this layout, with its ports.", f"Open {name}",
                          lambda: window.load_configuration_from_file(export[0]))
        self.refresh_button()

    def _find_stackup(self, name):
        """The path of a stackup file of which the layout knows only the name, None if it is not found"""
        window, gds = self.window, self._path()
        export = self._export_settings()
        named = ((export[1].get("saved_values") or {}).get("SubstrateFile") or "") if export else ""
        places = [os.path.join(os.path.dirname(gds), named)] if os.path.basename(named.replace("\\", "/")) == name else []
        places += [os.path.join(folder, name) for folder in (
            os.path.dirname(gds), os.path.dirname(window.saved_values.get("SubstrateFile") or ""),
            window.own_stackup_folder()) if folder]
        found = next((path for path in places if os.path.isfile(path)), None) or own_stackup_path(f"setupsim/data/{name}")
        return found.replace("\\", "/") if found else None

    def _take_all(self, entries):
        window, name = self.window, os.path.basename(self._path())
        taken = []
        # the stackup first: the Ports tab lists its layers. One that the designer has chosen stays
        stackup, action = window.saved_values.get("SubstrateFile") or "", ()
        chosen = os.path.isfile(stackup) and not (self._taken and same_path(self._taken["stackup"], stackup))
        note = path = ""
        if chosen and entries.stackup and os.path.basename(stackup) != entries.stackup:
            note = f" It was exported with the stackup {entries.stackup}, this model uses {os.path.basename(stackup)}."
        elif not chosen and entries.stackup:
            path = self._find_stackup(entries.stackup) or ""
            if path:
                window.file_tab.set_XML_file(path)
            else:
                note = f" Its stackup {entries.stackup} was not found."
                action = ("Choose the stackup ...", window.file_tab.browse_XML_file)

        messages = window.apply_layout_objects({"ports": entries.ports}) or []
        window.ports_tab.save_values()
        self._taken = {"ports": self._own_ports(), "stackup": path}
        window.file_tab.purpose_edit.setText(", ".join(str(number) for number in entries.purposes))
        window.saved_values["purpose"] = list(entries.purposes)
        window.mesh_tab.take_port_walls(entries.walls)
        window.mesh_tab.save_values()
        if entries.ports:
            taken.append(f"{len(entries.ports)} port" + ("s" if len(entries.ports) > 1 else ""))
        if entries.walls:
            taken.append(f"port wall{'s' if len(entries.walls) > 1 else ''} at {_list(entries.walls)}")
        taken.append(f"datatype{'s' if len(entries.purposes) > 1 else ''} {_list(entries.purposes)}")
        if path:
            taken.append(f"stackup {entries.stackup}")
        text = f"Taken from {name}: {', '.join(taken)}.{note}"
        self._log("\n".join([text] + ([f"Stackup: {path}"] if path else []) + messages
                            + [line for line in [self._left_out(entries)] if line]))
        export = self._export_settings()
        if export is not None:
            settings = os.path.basename(export[0])
            text += f" {settings} is the settings file of this layout."
            action += (f"Open {settings}", lambda: window.load_configuration_from_file(export[0]))
        self._say(text, *action)
        window.show_stackup_bar()

    # ---------- a model is open, and the layout says something else ----------

    def refresh_notice(self):
        """Say if a sealed layout has other ports or port walls than the model, with an Update button. Once for the same
        differences: they can be meant."""
        window = self.window
        if not window.info_bar.isHidden() or window.script_model is not None or window.piece_set is not None:
            return
        entries = self.entries(look_again=bool(self._entries) and any(
            known.sealed or known.changed or known.too_new for known in self._entries.values()))
        if entries is None:
            return
        name = os.path.basename(self._path())
        if entries.too_new:
            if self._shown != entries.too_new:
                self._shown = entries.too_new
                self._say(f"{name} was exported by a newer version of the KLayout plug-in: {entries.too_new}. Its ports "
                          "and settings are not taken from it. Please update setupSim.", "Look for an update",
                          window.show_version)
            return
        if not self._is_em_model() or not self._counts(entries):
            return
        found, walls = differences(self._own_ports(), window.saved_values, entries)
        if not window.simulator.capabilities.port_walls:
            walls = []
        if not (found or walls) or self._shown == (found, walls):
            return
        if window._config_changes_on_disk()[1] or window._changes_of_the_export() is not None:
            return          # the settings file of the export says it already
        self._shown = (found, walls)
        note = (f"{name} was exported with a port wall at {_list(walls)}, which this model doesn't have. Check the "
                "boundaries on the Mesh tab.") if walls else ""
        if not found:
            self._say(note)
            return
        more = "; ..." if len(found) > 2 else ""
        self._say(f"{name} differs from this model, for example after a new export: {'; '.join(found[:2])}{more}. The "
                  "update takes the ports, with impedance and voltage, and the datatypes. All other settings stay."
                  + (" " + note if note else ""), "Update from it", lambda: self._update(entries))

    def model_opened(self):
        """A settings file was opened: say what is different, also if it was said for the model before."""
        self._shown = self._taken = None
        self.refresh_notice()
        self.refresh_button()

    def _update(self, entries):
        """Take ports and datatypes of a sealed layout into the model that is open."""
        window = self.window
        numbers = {port["portnumber"] for port in entries.ports}
        # port shapes that have no settings in the layout, and got them in the program
        own = [port for port in self._own_ports()
               if port.get("source_layernum") in entries.left_out and port.get("portnumber") not in numbers]
        purposes = sorted(purposes_of(window.saved_values) | set(entries.purposes))
        window.apply_config_update({"saved_values": {"purpose": purposes}, "ports": (entries.ports or self._own_ports())
                                    + (own if entries.ports else [])}, os.path.dirname(self._path()))
        note = self._wall_note(entries)
        self._log(f"Taken from {os.path.basename(self._path())}: ports and datatypes." + ("\n" + note if note else ""))
        if note:
            self._say(note)

    def _wall_note(self, entries):
        boundary = ["PORTWALL" if side in entries.walls else "ABC" for side in WALL_SIDES] + ["ABC"] * 2
        return self.window._port_wall_text({"saved_values": {"boundary": boundary}})

    # ---------- the button on the Ports tab ----------

    def refresh_button(self):
        """The button is there if the layout has port settings."""
        if not self._is_em_model():
            return
        entries = self.entries() if self.window.piece_set is None else None
        self.window.ports_tab.take_ports_button.setVisible(bool(entries is not None and entries.ports))

    def take_ports(self):
        """The button: the ports of the table come from the layout."""
        window, gds = self.window, os.path.basename(self._path())
        entries = self.entries(look_again=True)
        if entries is None or not entries.ports:
            window.statusBar().showMessage(f"{gds or 'The layout'} has no port settings.", 8000)
            self.refresh_button()
            return
        source, ports = gds, entries.ports
        window.ports_tab.save_values()
        if not self._counts(entries):
            export = self._export_settings()
            others = port_differences(entries.ports, export[1].get("ports") or []) if export is not None else []
            if others and export[1].get("ports"):
                choice = self._ask_which_ports(gds, entries, os.path.basename(export[0]), others)
                if choice is None:
                    return
                if choice == "settings":
                    source, ports = os.path.basename(export[0]), export[1]["ports"]
        own = self._own_ports()
        changes = port_differences(own, ports) if own else []
        if changes and QMessageBox.question(
                window, "Take ports from the layout",
                f"The ports of {source} replace the ports in the table:\n  " + "\n  ".join(changes[:8])
                + ("\n  ..." if len(changes) > 8 else "")) != QMessageBox.Yes:
            return
        messages = window.apply_layout_objects({"ports": ports}) or []
        window.ports_tab.save_values()
        lines = [f"{len(ports)} port{'s' if len(ports) > 1 else ''} taken from {source}, with impedance and voltage."]
        if source == gds:
            lines += [self._left_out(entries), self._wall_note(entries) if self._counts(entries) else ""]
        text = " ".join(line for line in lines + messages if line)
        self._log(text)
        self._say(text)

    def _ask_which_ports(self, gds, entries, settings, others):
        """An older export: its settings file has other ports than the layout. "settings", "layout" or None"""
        why = f"{gds} was changed after the export: {entries.changed}." if entries.changed else \
            (f"{gds} was exported by an older version of the KLayout plug-in. Via ports can have the opposite direction "
             "in such a file.")
        box = QMessageBox(self.window)
        box.setWindowTitle("Take ports from the layout")
        box.setIcon(QMessageBox.Question)
        box.setText(f"{why}\n\nIn its settings file {settings}, the ports are different:\n  " + "\n  ".join(others[:8])
                    + ("\n  ..." if len(others) > 8 else ""))
        take = box.addButton(f"Take the ports of {settings}", QMessageBox.AcceptRole)
        layout = box.addButton(f"Take the ports of {gds}", QMessageBox.ActionRole)
        cancel = box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(take)
        box.setEscapeButton(cancel)
        box.exec()
        return {id(take): "settings", id(layout): "layout"}.get(id(box.clickedButton()))

    # ---------- before a model is made ----------

    def can_be_built(self, title):
        """False, with a message, if the export says that a program needs something that this version doesn't know."""
        entries = self.entries(look_again=True) if self._entries else None
        if entries is None or not entries.unknown_needs:
            return True
        QMessageBox.warning(self.window, title,
                            f"{os.path.basename(self._path())} can't be simulated with this version of setupSim: "
                            f"{entries.too_new}. Please update setupSim (Help > Version information).")
        return False
