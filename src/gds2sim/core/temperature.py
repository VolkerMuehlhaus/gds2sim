# The model temperature (settings['temperature']) and the temperature coefficients of the stackup. The values at a
# temperature are calculated by the stackup package (materials_list.at_temperature()); this module only says what a
# program tells about it, also when the stackup has no temperature coefficients at all.


def has_coefficients(materials_list):
    """Does a material of the stackup have temperature coefficients (TC1, TC2)? Without one, the model temperature
    changes nothing."""
    return any(getattr(material, "has_temperature_coefficients", False)
               for material in getattr(materials_list, "materials", []))


def no_effect(temperature):
    return (f"WARNING: settings['temperature'] = {float(temperature):g} degC has no effect: no material of the "
            "stackup has temperature coefficients (TC1, TC2), so the model has the values of the stackup as they are.")


def lines(materials_list, temperature):
    """What to tell about a model at this temperature (degC): the lines of the stackup package (which materials have
    values at the temperature, and a warning outside their valid range), or a warning that the temperature changes
    nothing in this stackup."""
    if not has_coefficients(materials_list):
        return [no_effect(temperature)]
    return list(materials_list.temperature_lines(temperature))
