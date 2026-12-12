"""Explicit source wavelengths and undoable path edits; no spectral conversion."""

import math

SOURCES = {"laser", "white_light", "variable_laser", "sample_holder"}
TERMINAL_KINDS = {"ccd", "single_photon", "photodiode", "dump", "spectrometer"}


def upstream_sources(sch, eid):
    seen, todo, origins = set(), [eid], set()
    while todo:
        current = todo.pop()
        if current in seen:
            continue
        seen.add(current)
        el = sch.elements.get(current)
        if el is not None and el.kind in SOURCES:
            origins.add(current)
            continue
        todo.extend(k.source for k in sch.links.values() if k.target == current)
    return origins


def inherited_wavelength(sch, eid, default=None):
    origins = upstream_sources(sch, eid)
    if any(sch.elements[s].kind == "sample_holder" for s in origins):
        if eid in origins and sch.elements[eid].kind == "sample_holder":
            return sch.elements[eid].optics.get("emission_nm")
        wavelengths = {link.wavelength_nm for link in sch.links.values() if link.target == eid}
        return wavelengths.pop() if len(origins) == len(wavelengths) == 1 else None
    variable = [s for s in origins if sch.elements[s].kind == "variable_laser"
                or (sch.elements[s].kind == "laser" and "wavelength_nm" in sch.elements[s].optics)]
    if not variable:
        return default
    if len(origins) != 1:
        return None  # mixed sources do not define one automatic wavelength
    value = sch.elements[variable[0]].optics.get("wavelength_nm")
    try:
        value = float(value) if value is not None else None
    except (TypeError, ValueError, OverflowError):
        return None
    return value if value is not None and math.isfinite(value) and value > 0 else None


def propagation_changes(sch, source_id, wavelength_nm):
    if wavelength_nm is not None and (not math.isfinite(wavelength_nm) or wavelength_nm <= 0):
        raise ValueError("Wavelength must be a finite positive number, or unspecified.")
    changes, seen, todo = {}, set(), [source_id]
    while todo:
        current = todo.pop()
        if current in seen:
            continue
        seen.add(current)
        el = sch.elements.get(current)
        if el is None or el.kind in TERMINAL_KINDS:
            continue
        if upstream_sources(sch, current) != {source_id}:
            continue
        for link in sch.links.values():
            if link.source != current:
                continue
            if link.wavelength_nm != wavelength_nm:
                from .model import WAVELENGTH_COLORS
                color = next((c for nm, c in WAVELENGTH_COLORS.values() if nm == wavelength_nm), link.color)
                changes[link.id] = ({"wavelength_nm": link.wavelength_nm, "color": link.color},
                                    {"wavelength_nm": wavelength_nm, "color": color})
            todo.append(link.target)
    return changes
