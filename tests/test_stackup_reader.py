"""util_stackup_reader: the reader of simstackup for model scripts, which stops with a message on a bad file."""
import os

import pytest
import simstackup

from gds2sim import util_stackup_reader as stackup_reader
from gds2sim.core import utilities

PATH = utilities.get_stackup_path("SG13G2_FEM_300um.xml")


def changed(tmp_path, old, new):
    with open(PATH, encoding="utf-8") as f:
        text = f.read()
    assert old in text
    path = tmp_path / "stackup.xml"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return str(path)


def test_it_is_the_reader_of_simstackup():
    _, _, layers = stackup_reader.read_substrate(PATH)
    assert type(layers) is simstackup.reader.metal_layers_list is stackup_reader.metal_layers_list
    assert stackup_reader._parse_schema_version("3.2") == (3, 2)
    with pytest.raises(AttributeError, match="no_such_name"):
        stackup_reader.no_such_name


@pytest.mark.parametrize("overrides, text", [({"no_such_name": 1}, 'ERROR: variable_overrides references variable "no_such_name"'),
                                             ({"total_thickness": -5}, 'ERROR: Variable "total_thickness"')])
def test_an_error_is_printed_and_stops(capsys, overrides, text):
    with pytest.raises(SystemExit):
        stackup_reader.read_substrate(PATH, variable_overrides=overrides)
    assert capsys.readouterr().out.startswith(text)


def test_a_missing_file_stops(capsys, tmp_path):
    with pytest.raises(SystemExit):
        stackup_reader.read_substrate(os.path.join(str(tmp_path), "missing.xml"))
    assert capsys.readouterr().out.startswith("ERROR: stackup file not found")


def test_a_warning_is_printed_each_time(capsys, tmp_path):
    path = changed(tmp_path, '<Layer ', '<Layer Colour="1" ')
    for _ in range(2):
        stackup_reader.read_substrate(path)
        assert "attribute Colour is not known and is ignored" in capsys.readouterr().out


def test_circular_derived_layers_stop_the_layout_reader(tmp_path, capsys):
    import xml.etree.ElementTree as ET
    import gdstk
    from gds2sim.core.layout import gds_reader
    from gds2sim.core.messages import ModelError
    library = gdstk.Library()
    library.new_cell("top").add(gdstk.rectangle((0, 0), (10, 10), layer=1))
    library.write_gds(str(tmp_path / "layout.gds"))
    derived = stackup_reader.derived_layers_list()
    for name, number, operand in (("A", 1, 2), ("B", 2, 1)):
        derived.append(stackup_reader.derived_layer(ET.fromstring(
            f'<DerivedLayer Name="{name}" Layer="{number}" Operation="SIZE" Oversize="1"><Operand Layer="{operand}" />'
            '</DerivedLayer>')))
    # read_layout() raises, read_gds() of model scripts ends with the message
    with pytest.raises(ModelError, match="Circular"):
        gds_reader.read_layout(str(tmp_path / "layout.gds"), [1, 2], derived_layers=derived)
    with pytest.raises(SystemExit) as stopped:
        gds_reader.read_gds(str(tmp_path / "layout.gds"), [1, 2], derived_layers=derived)
    assert stopped.value.code == 1 and "ERROR: Circular" in capsys.readouterr().out
