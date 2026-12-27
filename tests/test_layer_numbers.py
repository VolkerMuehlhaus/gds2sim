"""Layer numbers: layernum of a stackup layer is a number that knows its layer and datatype (layer_key of
simstackup), so it is compared with the layer number of a polygon and used as a key without int() or str()."""
import simstackup

from gds2sim import util_stackup_reader as stackup_reader
from gds2sim.core import utilities
from gds2sim.core.layout import gds_reader


def test_a_polygon_and_its_stackup_layer_have_the_same_number():
    _, _, layers = stackup_reader.read_substrate(utilities.get_stackup_path("SG13G2_FEM_300um.xml"))
    metal = layers.getbylayername("TopMetal2")
    polygons = gds_reader.all_polygons_list()
    polygons.add_rectangle(0, 0, 10, 10, 134)
    polygons.add_rectangle(0, 0, 10, 10, 201, is_port=True)

    polygon, port = polygons.polygons
    assert type(metal.layernum) is simstackup.layer_key
    assert polygon.layernum == metal.layernum and port.layernum != metal.layernum
    assert {metal.layernum: metal.name}[polygon.layernum] == "TopMetal2"
    assert polygon.layernum in layers.getlayernumbers() and port.layernum not in layers.getlayernumbers()
    assert layers.getbylayernumber(polygon.layernum) is metal and layers.getbylayernumber(port.layernum) is None
    assert metal.layernum in polygons.bounding_box.bounding_boxes


def test_a_layer_with_a_datatype():
    key = simstackup.layer_key(68, 20)
    polygon = gds_reader.gds_polygon(key)
    assert polygon.layernum == 10006800020 == key and key.text == "68/20"
    assert (polygon.gds_layer, polygon.gds_datatype) == (68, 20) and "Layer = 68/20" in str(polygon)
    assert gds_reader.gds_polygon(10006800020).layernum == key
