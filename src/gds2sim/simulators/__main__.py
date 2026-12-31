"""The simulators and what each one supports.

    python -m gds2sim.simulators            # for people
    python -m gds2sim.simulators --json     # for other programs, see doc/FOR_OTHER_TOOLS.md
"""

import argparse
import dataclasses
import json

from . import SIMULATORS, as_data


def as_text():
    lines = []
    for simulator in SIMULATORS:
        lines.append(f"{simulator.name}: {simulator.label}"
                     + (" (experimental: for model scripts only)" if simulator.experimental else ""))
        for key, value in dataclasses.asdict(simulator.capabilities).items():
            if isinstance(value, bool):
                value = "yes" if value else "no"
            elif isinstance(value, (list, tuple)):
                value = ", ".join(str(item) for item in value) or "-"
            lines.append(f"  {key.replace('_', ' ')}: {value or '-'}")
        lines.append("")
    return "\n".join(lines[:-1])


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m gds2sim.simulators",
                                     description="List the simulators and what each one supports.")
    parser.add_argument("--json", action="store_true", help="as data for other programs")
    args = parser.parse_args(argv)
    print(json.dumps(as_data(), indent=2, allow_nan=False) if args.json else as_text())


if __name__ == "__main__":
    main()
