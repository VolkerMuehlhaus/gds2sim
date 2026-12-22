"""Draw the two overview pictures of the README, each for a light and a dark page.

    python doc/overview/make_overview.py

Writes overview_{now,before}_{light,dark}.svg next to this file. It needs only Python.
"""
from html import escape
from pathlib import Path

HERE = Path(__file__).parent
WIDTH = 960
COLUMNS = [264, 434, 604, 774]      # left edges of the four solver columns, the same in both pictures
COLUMN = 157                        # their width
RIGHT = COLUMNS[-1] + COLUMN

THEMES = {
    "light": dict(page="#ffffff", frame="#f4f6f8", line="#c3cad2", box="#ffffff", text="#1f2328", soft="#59636e",
                  gui="#3d4957", guitext="#ffffff", guisoft="#d5dbe2", tint=0.13,
                  palace="#257de0", elmer="#f47230", openems="#00b894"),
    "dark": dict(page="#0d1117", frame="#161b22", line="#444c56", box="#212830", text="#f0f6fc", soft="#9ba5b0",
                 gui="#c5ced8", guitext="#161b22", guisoft="#3d4957", tint=0.22,
                 palace="#338ced", elmer="#e76624", openems="#00a888"),
}


class Picture:
    def __init__(self, theme, height, title, description):
        self.c = THEMES[theme]
        self.parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" height="{height}" '
            f'role="img" font-family="-apple-system, \'Segoe UI\', \'Noto Sans\', Helvetica, Arial, sans-serif">',
            f'<title>{escape(title)}</title>', f'<desc>{escape(description)}</desc>',
            f'<defs><marker id="tip" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
            f'orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="{self.c["soft"]}"/></marker></defs>',
            f'<rect width="{WIDTH}" height="{height}" rx="10" fill="{self.c["page"]}"/>']
        self.text(20, 34, title, 20, bold=True)

    def text(self, x, y, text, size=13, color="text", bold=False, anchor="start"):
        weight = ' font-weight="600"' if bold else ""
        self.parts.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{self.c[color]}" text-anchor="{anchor}"'
                          f'{weight}>{escape(text)}</text>')

    def rect(self, x, y, w, h, fill="box", line="line", dashed=False, radius=8, opacity=None, thick=1.2):
        extra = ' stroke-dasharray="5 4"' if dashed else ""
        extra += f' fill-opacity="{opacity}"' if opacity is not None else ""
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{self.c[fill]}" '
                          f'stroke="{self.c[line]}" stroke-width="{thick}"{extra}/>')

    def box(self, x, y, w, h, title, lines=(), size=14, soft="soft", color="text", **style):
        """A box with a title and lines of text, centered."""
        self.rect(x, y, w, h, **style)
        top = y + h / 2 - (len(lines) * 17) / 2 + 5
        self.text(x + w / 2, top, title, size, color, bold=True, anchor="middle")
        for number, line in enumerate(lines, 1):
            self.text(x + w / 2, top + 17 * number, line, 12.5, soft, anchor="middle")

    def bridge(self, x, y, h, solver, title, lines):
        self.box(x, y, COLUMN - 14, h, title, lines, size=15, fill=solver, line=solver, opacity=self.c["tint"], thick=1.8)

    def arrow(self, *points, tip=True):
        path = "M" + " L".join(f"{x},{y}" for x, y in points)
        marker = ' marker-end="url(#tip)"' if tip else ""
        self.parts.append(f'<path d="{path}" fill="none" stroke="{self.c["soft"]}" stroke-width="1.6"{marker}/>')

    def solvers(self, y, bridges):
        """The three solvers, below their bridges, which end at the height bridges."""
        for column in COLUMNS:
            self.arrow((column + COLUMN / 2, bridges + 2), (column + COLUMN / 2, y - 3))
        for solver, name, first, last in (("palace", "Palace", 0, 0), ("elmer", "Elmer", 1, 2),
                                          ("openems", "openEMS", 3, 3)):
            x = COLUMNS[first]
            width = COLUMNS[last] + COLUMN - x
            self.parts.append(f'<rect x="{x}" y="{y}" width="{width}" height="40" rx="20" fill="{self.c[solver]}" '
                              f'fill-opacity="{self.c["tint"]}" stroke="{self.c[solver]}" stroke-width="1.8"/>')
            self.text(x + width / 2, y + 25, name, 15, bold=True, anchor="middle")
        self.text(20, y + 18, "Field solvers", 14, bold=True)
        self.text(20, y + 35, "installed separately", 12.5, "soft")

    def save(self, name):
        (HERE / name).write_text("\n".join(self.parts + ["</svg>", ""]), encoding="utf-8", newline="\n")


BRIDGES = [("palace", "Palace", ("EM, finite elements",)), ("elmer", "Elmer EM", ("EM, finite elements",)),
           ("elmer", "Elmer thermal", ("temperatures",)), ("openems", "openEMS", ("EM, FDTD",))]


def now(theme):
    p = Picture(theme, 556, "gds2sim: one library and one GUI for all solvers",
                "The gds2sim repository has the GUI setupSim, the library gds2sim with code shared by all simulators, "
                "and one solver bridge each for Palace, Elmer EM, Elmer thermal and openEMS. simstackup is a separate "
                "lightweight package that reads the XML stackup. The solvers are installed separately.")
    left, right = COLUMNS[0] + 7, RIGHT - 7
    # the repository
    p.rect(left - 28, 54, right - left + 56, 412, fill="frame", radius=12)
    p.text(left, 77, "This repository", 13, "soft", bold=True)
    p.box(left - 14, 88, right - left + 28, 76, "setupSim: the joint GUI",
          ("EM and thermal models for all solvers in one window,", "with stackup editor, result viewer and field viewer"),
          size=16, color="guitext", soft="guisoft", fill="gui", line="gui")
    # the library
    p.rect(left - 14, 178, right - left + 28, 274, radius=10)
    p.text(left, 202, "gds2sim: the library", 16, bold=True)
    p.text(left, 224, "Shared code, there once for all solvers", 13, "soft")
    names = [("Layout", "GDSII reader"), ("Ports", "and heat sources"), ("Meshing", "3D mesh or grid"),
             ("Run", "PC, WSL, server"), ("Results", "S-param., fields")]
    step = (right - left + 10) / len(names)
    for number, (title, line) in enumerate(names):
        p.box(round(left + number * step, 1), 236, round(step - 10, 1), 58, title, (line,), fill="frame")
    p.text(left, 326, "Solver bridges: write the solver's input, start it, read its results", 13, "soft")
    for column, (solver, title, lines) in zip(COLUMNS, BRIDGES):
        p.bridge(column + 7, 340, 98, solver, title, ("bridge",) + lines)
    # the input and simstackup
    edge = left - 16
    p.box(20, 88, 180, 76, "Model scripts", ("your own, in Python;", "old ones still run"), dashed=True)
    p.arrow((200, 126), (220, 126), (220, 194), (edge, 194))
    p.box(20, 186, 180, 46, "GDSII layout")
    p.arrow((200, 216), (edge, 216))
    p.box(20, 246, 180, 100, "simstackup", ("separate, lightweight", "package: reads, checks,", "writes stackup files"),
          size=16, line="soft", fill="frame", thick=2)
    p.arrow((200, 296), (edge, 296))
    p.box(20, 392, 180, 46, "XML stackup", ("one file for all solvers",))
    p.arrow((110, 392), (110, 349))
    p.solvers(498, 438)
    p.save(f"overview_now_{theme}.svg")


def before(theme):
    p = Picture(theme, 520, "Until now: separate packages",
                "setupEM and setupThermal are the GUI for gds2palace, which supports Palace, Elmer EM and Elmer "
                "thermal. gds2openEMS supports openEMS from model scripts, setupEM does not. Both packages have their own copy of "
                "the layout reader, the stackup reader and the code for ports.")
    left = COLUMNS[0]
    three = COLUMNS[2] + COLUMN - left
    two = COLUMNS[1] + COLUMN - left
    p.box(left, 54, two, 76, "setupEM, setupThermal", ("GUI for Palace and Elmer,", "two programs"), size=16,
          color="guitext", soft="guisoft", fill="gui", line="gui")
    p.box(COLUMNS[2], 54, COLUMN, 76, "Model scripts", ("your own, in Python",), dashed=True)
    p.box(COLUMNS[3], 54, COLUMN, 76, "Model scripts", ("only, not in setupEM",), dashed=True)
    # the input, for both packages
    p.box(20, 82, 180, 44, "GDSII layout")
    p.box(20, 134, 180, 66, "XML stackups", ("one file for FEM,", "another for FDTD"))
    p.arrow((200, 167), (225, 167), (225, 150), (COLUMNS[3] + COLUMN / 2, 150), (COLUMNS[3] + COLUMN / 2, 173))
    p.arrow((200, 104), (225, 104), (225, 150), tip=False)
    p.arrow((left + three / 2, 150), (left + three / 2, 173))
    # the two libraries
    for x, w, name in ((left - 3, three + 6, "gds2palace"), (COLUMNS[3] - 3, COLUMN + 6, "gds2openEMS")):
        p.rect(x, 176, w, 254, fill="frame", radius=12)
        p.text(x + 10, 200, name, 16, bold=True)
    names = [("Layout reader", 214), ("Stackup reader", 246), ("Ports, mesh, run", 278)]
    for title, y in names:
        p.box(left + 7, y, three - 14, 26, title, size=13)
        p.box(COLUMNS[3] + 7, y, COLUMN - 14, 26, title, size=13)
    for column, (solver, title, lines) in zip(COLUMNS, BRIDGES):
        p.bridge(column + 7, 326, 90, solver, title, lines)
    p.text(20, 246, "Same tasks, code twice", 14, bold=True)
    p.text(20, 265, "Each package has its own", 12.5, "soft")
    p.text(20, 282, "copy, and each fix has to", 12.5, "soft")
    p.text(20, 299, "be made in both.", 12.5, "soft")
    p.solvers(462, 416)
    p.save(f"overview_before_{theme}.svg")


if __name__ == "__main__":
    for name in THEMES:
        now(name)
        before(name)
